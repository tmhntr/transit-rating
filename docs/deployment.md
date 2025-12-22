# Deployment Guide

This guide covers deploying the STM Transit Rating System to production.

## Prerequisites

- Linux server (Ubuntu 20.04+ or CentOS 8+ recommended)
- PostgreSQL 15+ with TimescaleDB extension
- Python 3.10+
- Nginx (for reverse proxy)
- Systemd (for service management)
- 2GB+ RAM, 20GB+ disk space

## Production Setup

### 1. System Preparation

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install dependencies
sudo apt install -y python3.10 python3.10-venv python3-pip postgresql-15 nginx

# Install TimescaleDB (optional but recommended)
sudo add-apt-repository ppa:timescale/timescaledb-ppa
sudo apt update
sudo apt install -y timescaledb-postgresql-15
```

### 2. PostgreSQL Configuration

```bash
# Create database and user
sudo -u postgres psql

CREATE DATABASE stm_transit_rating;
CREATE USER stm_user WITH PASSWORD 'secure_password_here';
GRANT ALL PRIVILEGES ON DATABASE stm_transit_rating TO stm_user;

# Enable TimescaleDB extension
\c stm_transit_rating
CREATE EXTENSION IF NOT EXISTS timescaledb;

# Convert observations table to hypertable (for better time-series performance)
SELECT create_hypertable('observations', 'scheduled_arrival');
```

### 3. Application Deployment

```bash
# Create application user
sudo useradd -m -s /bin/bash stm-transit
sudo su - stm-transit

# Clone repository
git clone https://github.com/yourusername/transit-rating.git
cd transit-rating

# Create virtual environment
python3.10 -m venv venv
source venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Configure environment
cp config/.env.example .env
nano .env  # Edit configuration
```

### 4. Environment Configuration

Production `.env` file:

```env
# Database (PostgreSQL)
DB_TYPE=postgresql
DB_HOST=localhost
DB_PORT=5432
DB_NAME=stm_transit_rating
DB_USER=stm_user
DB_PASSWORD=your_secure_password

# STM API
STM_API_KEY=your_production_api_key
STM_API_BASE_URL=https://api.stm.info/pub/od/gtfs-rt/ic/v2/

# Data Collection
PEAK_HOUR_INTERVAL=60
OFF_PEAK_INTERVAL=300
MAX_RETRIES=3

# Logging
LOG_LEVEL=INFO
LOG_FILE=logs/stm_transit.log
API_ERROR_LOG=logs/api_errors.log

# Application
ENVIRONMENT=production
DEBUG=False
```

### 5. Database Initialization

```bash
# Initialize schema
python scripts/setup_db.py

# Load GTFS static data
wget http://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip -O data/raw/gtfs_stm.zip
python scripts/setup_db.py --load-gtfs data/raw/gtfs_stm.zip --verify
```

## Service Management

### 1. Data Collector Service

Create systemd service file:

```bash
sudo nano /etc/systemd/system/stm-collector.service
```

```ini
[Unit]
Description=STM Transit Data Collector
After=network.target postgresql.service

[Service]
Type=simple
User=stm-transit
Group=stm-transit
WorkingDirectory=/home/stm-transit/transit-rating
Environment="PATH=/home/stm-transit/transit-rating/venv/bin"
ExecStart=/home/stm-transit/transit-rating/venv/bin/python scripts/collect_data.py
Restart=always
RestartSec=60
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

### 2. Dashboard Service

```bash
sudo nano /etc/systemd/system/stm-dashboard.service
```

```ini
[Unit]
Description=STM Transit Rating Dashboard
After=network.target postgresql.service

[Service]
Type=simple
User=stm-transit
Group=stm-transit
WorkingDirectory=/home/stm-transit/transit-rating
Environment="PATH=/home/stm-transit/transit-rating/venv/bin"
ExecStart=/home/stm-transit/transit-rating/venv/bin/streamlit run src/visualization/dashboard.py --server.port 8501 --server.address 127.0.0.1
Restart=always
RestartSec=30
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

### 3. Enable and Start Services

```bash
# Reload systemd
sudo systemctl daemon-reload

# Enable services
sudo systemctl enable stm-collector
sudo systemctl enable stm-dashboard

# Start services
sudo systemctl start stm-collector
sudo systemctl start stm-dashboard

# Check status
sudo systemctl status stm-collector
sudo systemctl status stm-dashboard
```

## Nginx Configuration

### 1. Configure Reverse Proxy

```bash
sudo nano /etc/nginx/sites-available/stm-transit
```

```nginx
server {
    listen 80;
    server_name transit-ratings.example.com;

    # Redirect HTTP to HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name transit-ratings.example.com;

    # SSL Configuration
    ssl_certificate /etc/letsencrypt/live/transit-ratings.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/transit-ratings.example.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    # Logging
    access_log /var/log/nginx/stm-transit_access.log;
    error_log /var/log/nginx/stm-transit_error.log;

    # Dashboard proxy
    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket support for Streamlit
        proxy_read_timeout 86400;
    }

    # Static files caching
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg)$ {
        expires 1d;
        add_header Cache-Control "public, immutable";
    }
}
```

### 2. Enable Site

```bash
sudo ln -s /etc/nginx/sites-available/stm-transit /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 3. SSL Certificate (Let's Encrypt)

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d transit-ratings.example.com
```

## Monitoring

### 1. Service Logs

```bash
# View collector logs
sudo journalctl -u stm-collector -f

# View dashboard logs
sudo journalctl -u stm-dashboard -f

# Application logs
tail -f /home/stm-transit/transit-rating/logs/stm_transit.log
```

### 2. Database Monitoring

```bash
# Connection to database
sudo -u postgres psql stm_transit_rating

# Check table sizes
SELECT schemaname, tablename, pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

# Observation count
SELECT COUNT(*) FROM observations;

# Recent ratings
SELECT stop_id, star_rating, calculated_at FROM stop_ratings ORDER BY calculated_at DESC LIMIT 10;
```

### 3. Performance Monitoring

Install monitoring tools:

```bash
# Install Prometheus exporter (optional)
pip install prometheus-client

# Monitor system resources
htop
iotop
```

## Maintenance

### Daily Tasks

```bash
# Backup database
pg_dump -U stm_user stm_transit_rating | gzip > backup_$(date +%Y%m%d).sql.gz

# Check service status
systemctl status stm-collector stm-dashboard

# Review error logs
grep ERROR /home/stm-transit/transit-rating/logs/stm_transit.log
```

### Weekly Tasks

```bash
# Update GTFS static data
wget http://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip -O data/raw/gtfs_stm.zip
python scripts/setup_db.py --load-gtfs data/raw/gtfs_stm.zip

# Analyze database performance
sudo -u postgres psql stm_transit_rating -c "VACUUM ANALYZE;"

# Check disk space
df -h
```

### Monthly Tasks

```bash
# Update application
cd /home/stm-transit/transit-rating
git pull
source venv/bin/activate
pip install -r requirements.txt --upgrade

# Restart services
sudo systemctl restart stm-collector
sudo systemctl restart stm-dashboard

# Archive old logs
cd logs
tar -czf archive_$(date +%Y%m).tar.gz *.log
mv archive_* /backup/logs/
> stm_transit.log  # Clear current log
```

## Backup Strategy

### Automated Backups

Create backup script:

```bash
nano /home/stm-transit/backup.sh
```

```bash
#!/bin/bash
BACKUP_DIR="/backup/stm-transit"
DATE=$(date +%Y%m%d_%H%M%S)

# Database backup
pg_dump -U stm_user stm_transit_rating | gzip > $BACKUP_DIR/db_$DATE.sql.gz

# Keep only last 30 days
find $BACKUP_DIR -name "db_*.sql.gz" -mtime +30 -delete
```

Add to crontab:
```bash
crontab -e
0 2 * * * /home/stm-transit/backup.sh
```

## Scaling Considerations

### Horizontal Scaling

- **Read replicas**: For dashboard queries
- **Multiple collectors**: Distribute routes across instances
- **Load balancer**: For dashboard across multiple instances

### Vertical Scaling

- **Database**: Increase PostgreSQL memory and connections
- **Application**: Increase worker processes for Streamlit

### Data Retention

Configure retention policies:

```sql
-- Keep detailed observations for 90 days
DELETE FROM observations WHERE scheduled_arrival < NOW() - INTERVAL '90 days';

-- Keep daily metrics for 2 years
DELETE FROM daily_metrics WHERE date < NOW() - INTERVAL '2 years';

-- Keep ratings forever (or as needed)
```

## Troubleshooting

### Service Won't Start

```bash
# Check logs
sudo journalctl -u stm-collector -n 100

# Verify environment
sudo -u stm-transit -i
cd transit-rating
source venv/bin/activate
python scripts/collect_data.py --test
```

### Database Connection Issues

```bash
# Check PostgreSQL is running
sudo systemctl status postgresql

# Test connection
psql -U stm_user -d stm_transit_rating -h localhost

# Check connection limits
sudo -u postgres psql -c "SHOW max_connections;"
```

### API Rate Limiting

```bash
# Check API error logs
grep "429" logs/api_errors.log

# Adjust collection intervals in .env
# Increase OFF_PEAK_INTERVAL to reduce requests
```

## Security

### Best Practices

1. **Firewall**: Only open ports 22, 80, 443
2. **Database**: Restrict PostgreSQL to localhost only
3. **API Keys**: Store in environment variables, never in code
4. **Updates**: Keep system and dependencies updated
5. **Monitoring**: Set up alerts for service failures

## Support

For deployment issues:
- Check logs: `sudo journalctl -u stm-collector -f`
- Review documentation: [README.md](../README.md)
- Open GitHub issue with logs and configuration
