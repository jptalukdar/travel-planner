# Create a new directory
mkdir osrm-data

# Move your map file into this new directory
cp north-eastern-zone-latest.osm.pbf osrm-data/

cd osrm-data

docker run -t -v "$(pwd):/data" ghcr.io/project-osrm/osrm-backend osrm-extract -p /opt/car.lua /data/north-eastern-zone-latest.osm.pbf
docker run -t -v "$(pwd):/data" ghcr.io/project-osrm/osrm-backend osrm-partition /data/north-eastern-zone-latest.osrm
docker run -t -v "$(pwd):/data" ghcr.io/project-osrm/osrm-backend osrm-customize /data/north-eastern-zone-latest.osrm
docker run -d -p 5000:5000 -v "$(pwd):/data" ghcr.io/project-osrm/osrm-backend osrm-routed --algorithm mld /data/north-eastern-zone-latest.osrm
