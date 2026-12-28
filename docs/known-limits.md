# Known limits

- Sensor readings are simulated, not measured.
- The dashboard forecast is a seasonal baseline. The trained model in `ml/` is not yet connected to it.
- AQI from hourly PM2.5 is indicative: the CPCB index for PM2.5 uses a 24-hour average.
- There is no login yet: anyone who can reach the API can upload readings and acknowledge alerts.
- The traffic simulation models one junction.
