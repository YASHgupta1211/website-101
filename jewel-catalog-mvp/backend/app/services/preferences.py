from typing import Literal

from pydantic import BaseModel, ConfigDict


class CatalogPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_type: Literal["Product only", "Female", "Male"] = "Product only"
    age_range: Literal["Young adult", "Mature adult"] = "Young adult"
    skin_tone: Literal[
        "Fair", "Light-medium", "Medium", "Deep", "Choose for me"
    ] = "Choose for me"
    outfit: Literal["Traditional", "Contemporary", "Formal"] = "Traditional"
    background: Literal[
        "Soft ivory", "Warm sand", "Midnight", "Luxury studio",
        "Wedding", "Festive", "Minimal", "Choose for me",
    ] = "Soft ivory"

    use_case: Literal["Product catalog", "Instagram post", "WhatsApp sharing"] = "Product catalog"

    def for_generation(self) -> dict:
        if self.model_type == "Product only":
            values = {
                "model_type": self.model_type,
                "background": self.background,
            }
        else:
            values = self.model_dump(exclude={'use_case'})
        if 'use_case' in self.model_fields_set:
            values['use_case'] = self.use_case
            if 'background' not in self.model_fields_set:
                values.pop('background', None)
        return values
