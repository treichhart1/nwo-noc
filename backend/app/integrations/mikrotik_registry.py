"""Bounded per-read fleet configuration; existing scheduler owns leases/receipts.

No cross-transaction cache, discovery, credentials in registry or fallback device.
"""
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.integrations.mikrotik_native import NativeConfig
from app.integrations.read_only import IntegrationFailure


class NativeRegistry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    format: int = Field(default=1, ge=1, le=1, strict=True)
    devices: tuple[NativeConfig, ...] = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def unique(self):
        if len({d.device_id for d in self.devices}) != len(self.devices):
            raise ValueError("Duplicate inventory device")
        if len({d.address for d in self.devices}) != len(self.devices):
            raise ValueError("Duplicate management address requires operator review")
        for device in self.devices:
            device.validate_connection()
            if device.allowed_addresses != (device.address,):
                raise ValueError("Each fleet device requires its own exact address scope")
        return self


def registry_config(path, device_id):
    from app.radio_poll import private_json
    try:
        registry = NativeRegistry.model_validate(private_json(path, max_bytes=1048576))
        for device in registry.devices:
            if device.device_id == device_id:
                return device
    except Exception:
        raise IntegrationFailure("configuration_invalid") from None
    raise IntegrationFailure("endpoint_denied")
