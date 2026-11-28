from enum import Enum
from typing import Annotated, List, Literal, Optional, Tuple, Union
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator


class RasterType(str, Enum):
    DTK50 = "dtk50"
    DTK25 = "dtk25"
    DTK10 = "dtk10"
    DTK5 = "dtk5"
    OSM = "osm"
    OTM = "otm"
    PAS = "pas"  # GURS lidar hillshade
    POF = "pof"  # GURS orthophoto
    EMPTY = ""


class ControlPointKind(str, Enum):
    CIRCLE = "circle"
    TRIANGLE = "triangle"
    DIRECTED_TRIANGLE = "directed_triangle"  # points to the next control point
    FINISH = "finish"
    DOT = "dot"
    SKIP = "skip"
    POINT = "point"


class ControlPointOptions(BaseModel):
    n: float  # northing in meters (D96/TM)
    e: float  # easting in meters (D96/TM)
    name: Optional[str] = None  # name of the control point
    kind: ControlPointKind
    color: str
    color_line: str
    connect_next: bool
    x: Optional[float] = None  # x position on the map (while drawing)
    y: Optional[float] = None  # y position on the map (while drawing)

class ControlPointFont(str, Enum):
    SANS = "sans"
    SERIF = "serif"

class ControlPointsConfig(BaseModel):
    cp_size: float  # size of the control point in meters
    cp_name_shadow: bool  # white outline around the name
    cp_center_dot: bool = False  # dot in the centre of circles, triangles and the finish
    cp_line_start_offset: float # offset for the start of the line in meters
    cp_font: ControlPointFont  # font for the control point name
    cp_report: bool = False  # separate PDF with coordinates, previews and the timeline of the points
    cps: List[ControlPointOptions] = Field(max_length=100) # Same limit as src/lib/api/validation.ts
    bounds: Optional[Tuple[float, float, float, float]] = None


# Markings in a footer below the map, or in a box over a map that fills the page
Layout = Literal["footer", "full_page"]


class MapBaseRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    id: str = ""
    map_w: float
    map_s: float
    map_e: float
    map_n: float
    epsg: str
    raster_type: RasterType
    raster_source: str = ""
    zoom_adjust: int
    pas_mix: int = 0  # strength in % of the lidar hillshade (PAS) multiplied over the base layer
    map_size_w_m: float
    map_size_h_m: float
    output_folder: str = ""

    @model_validator(mode='after')
    def validate_map_bounds(self) -> 'MapBaseRequest':
        if self.raster_type == RasterType.DTK25:
            self.epsg = "EPSG:3912"
        if self.map_w >= self.map_e:
            raise ValueError('map_w >= map_e')
        if self.map_s >= self.map_n:
            raise ValueError('map_s >= map_n')
        return self

    @field_validator("epsg")
    @classmethod
    def validate_epsg(cls, v: str) -> str:
        import re
        if not re.match(r'^EPSG:\d+$|^Brez$', v):
            raise ValueError('Koordinatni sistem je napačen (EPSG:xxxx ali Brez)')
        return v

    @field_validator('map_size_w_m')
    @classmethod
    def validate_map_size_w(cls, v: float) -> float:
        if v > 1:
            raise ValueError('Velikost karte je prevelika (širina, max 100 cm)')
        return v

    @field_validator('map_size_h_m')
    @classmethod
    def validate_map_size_h(cls, v: float) -> float:
        if v > 1:
            raise ValueError('Velikost karte je prevelika (višina, max 100 cm)')
        return v

    @field_validator('zoom_adjust')
    def validate_zoom_adjust(cls, v: int) -> int:
        if v not in [-1, 0, 1]:
            raise ValueError('Nivo podrobnosti je napačen (-1, 0 ali 1)')
        return v

    @field_validator('pas_mix')
    def validate_pas_mix(cls, v: int) -> int:
        if not 0 <= v <= 100:
            raise ValueError('Mešanje lidar senčenja je napačno (0-100 %)')
        return v


class MapPreviewRequest(MapBaseRequest):
    request_type: Literal["map_preview"]
    # Decide the paper margins, so the preview matches the map frame
    edge_wgs84: bool = True
    layout: Layout = "footer"


class MapReambulationRequest(MapBaseRequest):
    request_type: Literal["map_reambulation"]


class MapCreateRequest(MapBaseRequest):
    request_type: Literal["create_map"]
    target_scale: int
    edge_wgs84: bool
    layout: Layout = "footer"
    box_corner: Literal["nw", "ne", "sw", "se"] = "se"  # where the markings box goes in the full page layout
    mag_north: bool = False  # magnetic north lines over the map
    naslov1: str
    naslov2: str
    dodatno: str
    slikal: str = ""
    slikad: str = ""
    reambulation_layers: list[str] = []
    control_points: ControlPointsConfig
    dmv125_folder: str
    regenerate: bool = False # Recreating an expired map, its points may lie outside (older maps allowed it)

    @field_validator('target_scale')
    @classmethod
    def validate_target_scale(cls, v: int) -> int:
        if v < 1000 or v > 100000:
            raise ValueError('Merilo mora biti celo število med 1:1000 in 1:100000')
        return v

    @model_validator(mode='after')
    def validate_control_points_inside(self) -> 'MapCreateRequest':
        # Points far off the map would only cost report previews and tile downloads, 500 m slack like validation.ts
        for cp in self.control_points.cps:
            if not self.regenerate and not (self.map_w - 500 <= cp.e <= self.map_e + 500 and self.map_s - 500 <= cp.n <= self.map_n + 500):
                raise ValueError('Kontrolna točka je izven območja karte')
        return self

    @field_validator('naslov1')
    @classmethod
    def validate_naslov1(cls, v: str) -> str:
        if len(v) > 30:
            raise ValueError('Naslov (1) je predolg (max 30 znakov)')
        return v

    @field_validator('naslov2')
    @classmethod
    def validate_naslov2(cls, v: str) -> str:
        if len(v) > 30:
            raise ValueError('Naslov (2) je predolg (max 30 znakov)')
        return v

    @field_validator('dodatno')
    @classmethod
    def validate_dodatno(cls, v: str) -> str:
        if len(v) > 70:
            raise ValueError('Dodatna vrstica je predolga (max 70 znakov)')
        return v


Request = TypeAdapter(Annotated[
    Union[MapPreviewRequest, MapCreateRequest, MapReambulationRequest],
    Field(discriminator='request_type'),
])
