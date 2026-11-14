"""Both reviewed mutation sets applied independently to the BluPal source."""
import main_variants,supplement_variants
SOURCES=main_variants.SOURCES
def variants(*texts):
    yield from main_variants.variants(*texts)
    for item in supplement_variants.variants(*texts):
        if item[0]!='reference':yield item
