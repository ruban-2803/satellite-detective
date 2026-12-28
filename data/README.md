`quetzal1.csv.gz` is adapted from: Quetzal-1 CubeSat Team (2022), Quetzal-1 Telemetry,
https://github.com/Quetzal-1-CubeSat-Team/quetzal1-telemetry, licensed CC BY-SA 4.0. This file keeps that licence.

Changes: 15 of the 96 columns kept, plus `battery_sensor_error`. When the battery sensor failed it sent fixed codes
(2.5, 3.6 or 253 V with 0 or 253 % charge). Those readings were blanked and marked in the new column.
