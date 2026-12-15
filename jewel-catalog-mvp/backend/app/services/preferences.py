from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


JewelleryType = Literal["Jewellery Set", "Bracelet", "Earring", "Ring", "Bangles", "Necklace", "Pendant", "Payal", "Maang Teeka"]
ShotStyle = Literal["Macro", "Flat Lay", "Studio", "White Background", "Shop Display", "Indian Bridal", "Modern Wear", "Close-up", "Lifestyle"]
ExportPreset = Literal["Catalogue", "Instagram Post", "Lookbook", "Instagram Story", "WhatsApp Catalog"]
WORN_STYLES = {"Indian Bridal", "Modern Wear", "Close-up"}
# (group, prompt text). The prompt builder uses WORN_WISH_TEXT instead when a model wears the piece.
WISH_PRESETS = {
    'soft_daylight': ('lighting', 'Soft daylight: gentle, diffused window or open-shade light with soft shadows.'),
    'dramatic_shadows': ('lighting', 'Dramatic shadows: one hard directional light carving deep shadows, the piece itself fully lit.'),
    'minimal_studio': ('setting', 'Minimal studio: a clean, quiet single-colour backdrop and nothing else.'),
    'underwater': ('setting', 'Underwater: a real underwater photograph in clear, sunlit water; the piece rests on rippled pale sand '
                              'or floats among fine bubbles, with caustic light patterns playing across it.'),
    'clean_editorial': ('mood', 'Clean editorial: a restrained palette, precise composition and calm space.'),
    'festive_campaign': ('mood', 'Festive campaign: rich, celebratory colour, warm glow and festive details.'),
    'bengali_festive': ('wardrobe', 'Bengali festive wardrobe, such as a red-and-white sari or a kurta appropriate to the selected styling.'),
    'tamil_festive': ('wardrobe', 'Tamil festive wardrobe, such as a silk sari with jasmine flowers or a silk shirt and veshti.'),
    'kerala_festive': ('wardrobe', 'Kerala festive wardrobe, such as a cream-and-gold sari or mundu.'),
    'natural_pose': ('pose', 'Natural pose: relaxed, candid body language and a genuine expression, the jewellery clearly visible.'),
}
WORN_WISH_TEXT = {
    'underwater': 'Underwater: a real underwater photograph; the model fully submerged in clear, sunlit water, hair and '
                  'fabric floating, fine bubbles rising, caustic light rippling over the skin; serene, eyes open or '
                  'gently closed, no mask or snorkel. The piece is worn correctly and stays crisp and fully visible.',
}
MODEL_WISH_GROUPS = {'wardrobe', 'pose'}
# Provider canvases use multiples of 16. Each matches the final export ratio.
EXPORT_SIZES = {
    "Catalogue": ((960, 1280), (1080, 1440)),
    "Instagram Post": ((1024, 1024), (1080, 1080)),
    "Lookbook": ((1792, 1008), (1920, 1080)),
    "Instagram Story": ((1008, 1792), (1080, 1920)),
    "WhatsApp Catalog": ((1024, 1024), (1024, 1024)),
}


class CatalogPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jewellery_type: JewelleryType | None = None
    shot_style: ShotStyle | None = None
    export_preset: ExportPreset | None = None
    shot_type: Literal["Standard", "Close-up"] = "Standard"
    model_type: Literal["Product only", "Female", "Male"] = "Product only"
    age_range: Literal["20-30", "30-40", "40-50", "20-34", "35-49", "50+", "20-25", "25-30", "30-35", "35-40", "40-45", "45-50", "50-55", "55-60", "60+", "Young adult", "Mature adult"] = "20-25"
    skin_tone: Literal[
        "Fair", "Light-medium", "Medium", "Deep", "Choose for me"
    ] = "Choose for me"
    outfit: Literal["Traditional", "Modern", "Formal", "Contemporary"] = "Traditional"
    background: Literal[
        "Soft ivory", "Warm sand", "Midnight", "Luxury studio",
        "Nature", "Garden", "Beach", "Wedding", "Festive", "Marble", "Silk", "Minimal", "Choose for me",
    ] = "Soft ivory"

    use_case: Literal["Product catalog", "Instagram post", "WhatsApp sharing"] = "Product catalog"
    notes: str = Field(default='', max_length=400)
    wish_presets: list[str] = Field(default_factory=list, max_length=5)
    creative_direction: Literal['guided', 'surprise'] = 'guided'

    @model_validator(mode='after')
    def valid_shot(self):
        studio_fields = (self.jewellery_type, self.shot_style, self.export_preset)
        if any(studio_fields):
            if not all(studio_fields) or self.shot_type != 'Standard':
                raise ValueError('Choose a jewellery type, shot style and photo size.')
            if (self.shot_style in WORN_STYLES) != (self.model_type != 'Product only'):
                raise ValueError('Choose an adult model for worn shots only.')
        if self.shot_type == 'Close-up' and self.model_type != 'Product only':
            raise ValueError('Close-ups use product-only presentation.')
        if self.creative_direction == 'surprise' and not all(studio_fields):
            raise ValueError('Surprise me requires a jewellery type, shot selection and photo size.')
        groups = set()
        for wish in self.wish_presets:
            if wish not in WISH_PRESETS:
                raise ValueError('Choose a supported styling idea.')
            group = WISH_PRESETS[wish][0]
            if group in groups or (group in MODEL_WISH_GROUPS and self.model_type == 'Product only'):
                raise ValueError('Choose one styling idea per group and use model ideas for worn shots.')
            groups.add(group)
        return self

    def for_generation(self) -> dict:
        if self.model_type == "Product only":
            values = {
                "model_type": self.model_type,
                "background": self.background,
            }
        else:
            values = self.model_dump(exclude_none=True, exclude={'use_case', 'notes', 'shot_type', 'wish_presets', 'creative_direction'})
        if self.shot_style:
            values.update(jewellery_type=self.jewellery_type, shot_style=self.shot_style, export_preset=self.export_preset)
        if 'use_case' in self.model_fields_set:
            values['use_case'] = self.use_case
            if 'background' not in self.model_fields_set:
                values.pop('background', None)
        if self.notes.strip():
            values['notes'] = self.notes.strip()
        if self.wish_presets:
            values['wish_presets'] = self.wish_presets
        if self.creative_direction == 'surprise':
            values['creative_direction'] = 'surprise'
        if self.shot_type == 'Close-up':
            values['shot_type'] = self.shot_type
        return values
