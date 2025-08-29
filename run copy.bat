:: Create a new directory
@REM mkdir osrm-data

:: Copy your map file into this new directory
@REM copy north-eastern-zone-latest.osm.pbf osrm-data\

:: Change into the new directory
cd osrm-data

@REM :: Run the OSRM processing and server commands
@REM docker run -t -v "%cd%:/data" ghcr.io/project-osrm/osrm-backend osrm-extract -p /opt/car.lua /data/north-eastern-zone-latest.osm.pbf
@REM docker run -t -v "%cd%:/data" ghcr.io/project-osrm/osrm-backend osrm-partition /data/north-eastern-zone-latest.osrm
@REM docker run -t -v "%cd%:/data" ghcr.io/project-osrm/osrm-backend osrm-customize /data/north-eastern-zone-latest.osrm
docker run -d -p 5000:5000 -v "%cd%:/data" ghcr.io/project-osrm/osrm-backend osrm-routed --algorithm mld /data/north-eastern-zone-latest.osrm