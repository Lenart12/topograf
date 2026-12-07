from enum import Enum
from typing import Annotated, List, Literal, Optional, Tuple, Union
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator
import layout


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


GRID_EPSGS = ('EPSG:3794', 'EPSG:3912', 'EPSG:8687', 'EPSG:32633', 'Brez')  # Grids the form offers. Same as src/lib/api/dto.ts
GRID_STEPS = (500, 1000, 2000)  # Grid line spacings in metres the form offers. Same as src/lib/api/dto.ts
MAX_PAPER_M = (0.594, 0.42)  # A2 either way round, long and short side. Same as MAX_PAPER_CM in src/lib/api/dto.ts


class MapBaseRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    id: str = ""
    map_w: float
    map_s: float
    map_e: float
    map_n: float
    epsg: str
    grid_step: int
    raster_type: RasterType
    raster_source: str = ""
    zoom_adjust: int
    pas_mix: int = 0  # strength in % of the lidar hillshade (PAS) multiplied over the base layer
    map_size_w_m: float
    map_size_h_m: float
    output_folder: str = ""

    @property
    def grid_epsg(self) -> str:
        """The grid drawn: DTK25 maps always get D48/GK, epsg stays as sent so later sheets inherit the user's choice"""
        return "EPSG:3912" if self.raster_type == RasterType.DTK25 else self.epsg

    @property
    def grid_step_m(self) -> int:
        """The grid spacing drawn: DTK25 has its 1 km grid printed on the raster"""
        return 1000 if self.raster_type == RasterType.DTK25 else self.grid_step

    @model_validator(mode='after')
    def validate_map_bounds(self) -> 'MapBaseRequest':
        if self.map_w >= self.map_e:
            raise ValueError('map_w >= map_e')
        if self.map_s >= self.map_n:
            raise ValueError('map_s >= map_n')
        sides = sorted((self.map_size_w_m, self.map_size_h_m), reverse=True)
        if any(side > max_side for side, max_side in zip(sides, MAX_PAPER_M)):
            raise ValueError('Velikost karte je prevelika (največ A2, 42 × 59,4 cm)')
        return self

    @field_validator("epsg")
    @classmethod
    def validate_epsg(cls, v: str) -> str:
        if v not in GRID_EPSGS:
            raise ValueError('Koordinatni sistem je napačen')
        return v

    @field_validator("grid_step")
    @classmethod
    def validate_grid_step(cls, v: int) -> int:
        if v not in GRID_STEPS:
            raise ValueError('Razmik mreže je napačen')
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


# What a sheet after the first one changes, only the keys it sets (see MapCreateRequest.sheets)
class CpStyle(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: Optional[str] = None
    kind: Optional[ControlPointKind] = None
    color: Optional[str] = None
    color_line: Optional[str] = None
    connect_next: Optional[bool] = None


class SheetControlPoints(BaseModel):
    model_config = ConfigDict(extra='forbid')
    cp_size: Optional[float] = None
    cp_name_shadow: Optional[bool] = None
    cp_center_dot: Optional[bool] = None
    cp_line_start_offset: Optional[float] = None
    cp_font: Optional[ControlPointFont] = None
    cps: dict[int, CpStyle] = {}  # by the point's index in the course


class SheetOverride(BaseModel):
    model_config = ConfigDict(extra='forbid')
    map_w: Optional[float] = None
    map_s: Optional[float] = None
    map_e: Optional[float] = None
    map_n: Optional[float] = None
    map_size_w_m: Optional[float] = None
    map_size_h_m: Optional[float] = None
    epsg: Optional[str] = None
    grid_step: Optional[int] = None
    raster_type: Optional[RasterType] = None
    raster_source: Optional[str] = None
    zoom_adjust: Optional[int] = None
    pas_mix: Optional[int] = None
    target_scale: Optional[int] = None
    edge_wgs84: Optional[bool] = None
    layout: Optional[Layout] = None
    box_corner: Optional[Literal["nw", "ne", "sw", "se"]] = None
    mag_north: Optional[bool] = None
    naslov1: Optional[str] = None
    naslov2: Optional[str] = None
    dodatno: Optional[str] = None
    slikal: Optional[str] = None
    slikad: Optional[str] = None
    reambulation_layers: Optional[list[str]] = None
    control_points: Optional[SheetControlPoints] = None
    cp_range: Optional[Tuple[int, int]] = None


MAX_SHEETS = 5  # Same as src/lib/sheets.ts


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
    cp_range: Optional[Tuple[int, int]] = None  # The points this sheet draws (first, last), all when unset
    sheet_label: bool = True  # "List k/n" above the scale bar of a map with several sheets
    extra_sheets: List[SheetOverride] = Field([], max_length=MAX_SHEETS - 1)

    def sheets(self) -> List['MapCreateRequest']:
        """Every sheet as a full request: this one, then each extra sheet's values over it. The course is shared,
        an extra sheet only restyles its points; cp_range is the one value a sheet does not inherit."""
        base = self.model_dump(exclude={'extra_sheets', 'cp_range'})
        out = [self]
        for o in self.extra_sheets:
            d = o.model_dump(exclude_unset=True)
            cp = d.pop('control_points', {})
            styles = cp.pop('cps', {})
            if any(not 0 <= i < len(self.control_points.cps) for i in styles):
                raise ValueError('Slog kontrolne točke na listu se ne ujema s točkami')
            control_points = {**base['control_points'], **cp}
            control_points['cps'] = [{**c, **styles.get(i, {})} for i, c in enumerate(base['control_points']['cps'])]
            # The points were checked against all sheets together
            out.append(MapCreateRequest.model_validate({**base, **d, 'control_points': control_points, 'regenerate': True}))
        return out

    @field_validator('target_scale')
    @classmethod
    def validate_target_scale(cls, v: int) -> int:
        if v < 1000 or v > 100000:
            raise ValueError('Merilo mora biti celo število med 1:1000 in 1:100000')
        return v

    @model_validator(mode='after')
    def validate_sheets(self) -> 'MapCreateRequest':
        sheets = self.sheets()
        for s in sheets:
            if s.cp_range and not 0 <= s.cp_range[0] <= s.cp_range[1] < len(self.control_points.cps):
                raise ValueError('Razpon kontrolnih točk na listu je napačen')
            if not self.regenerate:
                max_title, max_dodatno = layout.markings_char_limits(
                    s.map_size_w_m, s.map_size_h_m, s.edge_wgs84, s.epsg, s.raster_type.value,
                    s.target_scale, s.layout, bool(s.slikal) + bool(s.slikad),
                )
                # The limits are typical lengths, longer text is drawn smaller
                if len(s.naslov1) > 2 * max_title:
                    raise ValueError(f'Naslov (1) je predolg (max {2 * max_title} znakov)')
                if len(s.naslov2) > 2 * max_title:
                    raise ValueError(f'Naslov (2) je predolg (max {2 * max_title} znakov)')
                if len(s.dodatno) > 2 * max_dodatno:
                    raise ValueError(f'Dodatna vrstica je predolga (max {2 * max_dodatno} znakov)')
        # Points far off every sheet would only cost report previews and tile downloads, 500 m slack like validation.ts
        for cp in self.control_points.cps:
            if not self.regenerate and not any(s.map_w - 500 <= cp.e <= s.map_e + 500 and s.map_s - 500 <= cp.n <= s.map_n + 500 for s in sheets):
                raise ValueError('Kontrolna točka je izven območja vseh listov karte' if len(sheets) > 1 else 'Kontrolna točka je izven območja karte')
        return self


Request = TypeAdapter(Annotated[
    Union[MapPreviewRequest, MapCreateRequest, MapReambulationRequest],
    Field(discriminator='request_type'),
])
