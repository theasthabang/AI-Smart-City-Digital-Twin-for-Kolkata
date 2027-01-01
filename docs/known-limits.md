# Known limits

- 20 of the 27 sensors are simulated, not measured.
- Real station data can arrive hours late.
- The LightGBM forecast covers the 7 real stations only. Simulated sensors use a seasonal baseline.
- AQI from hourly PM2.5 is indicative: the CPCB index for PM2.5 uses a 24-hour average.
- The traffic simulation models one junction and is not calibrated against real traffic.
- Vehicle counting uses one recorded video, not a live camera.
- The system runs locally. It is not hosted or load tested.