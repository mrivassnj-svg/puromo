import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).parent.parent))
from parser.dimension_math import DimensionMath
SPEC={"vendor":"waveshare","board_width_mm":65.0,"board_height_mm":30.1,"board_thickness_mm":1.6,"display_diagonal_inch":1.3,"display_width_mm":23.4,"display_height_mm":23.4,"resolution_w":240,"resolution_h":240,"gpio_header_mated_gap_mm":11.5,"tallest_component_mm":8.0}
def test_shell_bigger():
 g=DimensionMath(dict(SPEC)).compute(); assert g.shell_width_mm>65 and g.shell_depth_mm>0
def test_depth():
 g=DimensionMath(dict(SPEC)).compute(); assert abs(g.shell_depth_mm-32.0)<2.0
def test_deterministic():
 a=DimensionMath(dict(SPEC)).compute(); b=DimensionMath(dict(SPEC)).compute(); assert a.shell_depth_mm==b.shell_depth_mm
def test_cutout():
 g=DimensionMath(dict(SPEC)).compute(); assert g.display_cutout.w<=g.shell_width_mm
