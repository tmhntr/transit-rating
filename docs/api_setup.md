# STM API Setup Guide

This guide walks you through obtaining and configuring your STM API credentials.

## Obtaining an API Key

1. **Register for an Account**
   - Visit the [STM Developer Portal](https://portail.developpeurs.stm.info/apihub)
   - Click "Sign Up" or "Register"
   - Fill out the registration form with your details
   - Verify your email address

2. **Request API Access**
   - Log in to your developer account
   - Navigate to "My Applications" or "API Keys"
   - Click "Create New Application"
   - Provide application details:
     - Name: "STM Transit Rating System"
     - Description: "Transit stop performance analysis"
     - Usage: Development/Research/Production

3. **Obtain API Key**
   - After approval (usually instant), you'll receive an API key
   - Copy the API key - you'll need it for configuration

## API Endpoints

The STM provides several GTFS-Realtime endpoints:

### Base URL
```
https://api.stm.info/pub/od/gtfs-rt/ic/v2/
```

### Available Endpoints

1. **Trip Updates** - Real-time arrival/departure predictions
   ```
   GET /tripUpdates
   ```

2. **Vehicle Positions** - Real-time vehicle locations
   ```
   GET /vehiclePositions
   ```

3. **Service Alerts** - Service disruptions and alerts
   ```
   GET /alerts
   ```

## Configuration

### Environment Variables

Create a `.env` file in the project root:

```env
# STM API Configuration
STM_API_KEY=your_actual_api_key_here
STM_API_BASE_URL=https://api.stm.info/pub/od/gtfs-rt/ic/v2/

# GTFS Static Data
GTFS_STATIC_URL=http://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip
```

### Testing Your API Key

Test your API credentials:

```python
import requests

api_key = "your_api_key_here"
url = "https://api.stm.info/pub/od/gtfs-rt/ic/v2/tripUpdates"

headers = {
    'apikey': api_key,
    'Accept': 'application/x-protobuf'
}

response = requests.get(url, headers=headers)
print(f"Status: {response.status_code}")
print(f"Content length: {len(response.content)} bytes")
```

Expected output:
```
Status: 200
Content length: 50000+ bytes
```

## Rate Limits

The STM API has the following rate limits:

- **10 requests per second** (per API key)
- **10,000 requests per day** (per API key)

### Best Practices

1. **Respect Rate Limits**
   - The collector automatically enforces 10 req/sec limit
   - Monitor your daily usage

2. **Cache Responses**
   - Trip updates have 30-60 second validity
   - Don't fetch more frequently than necessary

3. **Handle Errors Gracefully**
   - Implement exponential backoff
   - Log all errors for monitoring

4. **Peak vs Off-Peak Collection**
   - Peak hours (7-9 AM, 4:30-6:30 PM): Fetch every 60 seconds
   - Off-peak: Fetch every 5 minutes
   - This optimizes data quality while respecting limits

## Troubleshooting

### Common Issues

**Error: 401 Unauthorized**
- Check your API key is correct
- Ensure you're passing the key in the `apikey` header

**Error: 429 Too Many Requests**
- You've exceeded rate limits
- Wait before retrying
- Reduce collection frequency

**Error: 503 Service Unavailable**
- STM API is temporarily down
- Implement retry logic with backoff
- Check STM status page

### API Status

Check STM service status:
- [STM Developer Portal Status](https://portail.developpeurs.stm.info/status)

### Support

For API-related issues:
- Email: support@stm.info
- Developer Portal: Submit a support ticket

## Data Format

### GTFS-Realtime Protocol Buffers

The STM API returns data in Protocol Buffer format (not JSON).

Install the required library:
```bash
pip install gtfs-realtime-bindings
```

Parse the response:
```python
from google.transit import gtfs_realtime_pb2

feed = gtfs_realtime_pb2.FeedMessage()
feed.ParseFromString(response.content)

for entity in feed.entity:
    if entity.HasField('trip_update'):
        print(f"Trip: {entity.trip_update.trip.trip_id}")
```

### Data Update Frequency

- **Trip Updates**: Updated every 20-30 seconds
- **Vehicle Positions**: Updated every 10-20 seconds
- **Service Alerts**: Updated as needed

## Additional Resources

- [GTFS-Realtime Reference](https://gtfs.org/realtime/reference/)
- [STM Open Data Portal](https://www.stm.info/en/about/developers)
- [Protocol Buffers Guide](https://developers.google.com/protocol-buffers)
