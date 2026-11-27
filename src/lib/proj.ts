import proj4 from 'proj4';

// D96/TM, the coordinate system of the DTK rasters and of all stored coordinates
proj4.defs(
	'EPSG:3794',
	'+proj=tmerc +lat_0=0 +lon_0=15 +k=0.9999 +x_0=500000 +y_0=-5000000 +ellps=GRS80 +towgs84=0,0,0,0,0,0,0 +units=m +no_defs +type=crs'
);

export default proj4;
