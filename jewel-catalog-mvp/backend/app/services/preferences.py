from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CatalogPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shot_type: Literal["Standard", "Close-up"] = "Standard"
    model_type: Literal["Product only", "Female", "Male"] = "Product only"
    age_range: Literal["20-25", "25-30", "30-35", "35-40", "40-45", "45-50", "50-55", "55-60", "60+", "Young adult", "Mature adult"] = "20-25"
    skin_tone: Literal[
        "Fair", "Light-medium", "Medium", "Deep", "Choose for me"
    ] = "Choose for me"
    outfit: Literal["Traditional", "Modern", "Formal", "Contemporary"] = "Traditional"
    background: Literal[
        "Soft ivory", "Warm sand", "Midnight", "Luxury studio",
        "Wedding", "Festive", "Minimal", "Choose for me",
    ] = "Soft ivory"

    use_case: Literal["Product catalog", "Instagram post", "WhatsApp sharing"] = "Product catalog"
    notes: str = Field(default='', max_length=400)

    @model_validator(mode='after')
    def valid_shot(self):
        if self.shot_type == 'Close-up' and self.model_type != 'Product only':
            raise ValueError('Close-ups use product-only presentation.')
        return self

    def for_generation(self) -> dict:
        if self.model_type == "Product only":
            values = {
                "model_type": self.model_type,
                "background": self.background,
            }
        else:
            values = self.model_dump(exclude={'use_case', 'notes', 'shot_type'})
        if 'use_case' in self.model_fields_set:
            values['use_case'] = self.use_case
            if 'background' not in self.model_fields_set:
                values.pop('background', None)
        if self.notes.strip():
            values['notes'] = self.notes.strip()
        if self.shot_type == 'Close-up':
            values['shot_type'] = self.shot_type
        return values
