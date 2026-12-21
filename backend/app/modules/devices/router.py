import uuid

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.db import DbSession
from app.core.deps import CurrentUser, require
from app.core.permissions import Perm
from app.models.enums import DeviceStatus, DeviceType
from app.modules.devices import service
from app.modules.devices.schemas import (
    DeviceAssign,
    DeviceCreate,
    DeviceExplant,
    DeviceModelCreate,
    DeviceModelOut,
    DeviceOut,
    ManufacturerCreate,
    ManufacturerOut,
)

catalog_router = APIRouter(tags=["Device catalogue"])
router = APIRouter(prefix="/devices", tags=["Devices"])


@catalog_router.get("/manufacturers", response_model=list[ManufacturerOut])
def list_manufacturers(db: DbSession,
                       _: CurrentUser = Depends(require(Perm.CATALOG_READ)),
                       ) -> list[ManufacturerOut]:
    return [ManufacturerOut.model_validate(m) for m in service.list_manufacturers(db)]


@catalog_router.post("/manufacturers", response_model=ManufacturerOut,
                     status_code=status.HTTP_201_CREATED)
def create_manufacturer(body: ManufacturerCreate, request: Request,
                        db: DbSession,
                        user: CurrentUser = Depends(require(Perm.CATALOG_MANAGE)),
                        ) -> ManufacturerOut:
    return ManufacturerOut.model_validate(service.create_manufacturer(db, body, user, request))


@catalog_router.get("/device-models", response_model=list[DeviceModelOut])
def list_device_models(db: DbSession,
                       _: CurrentUser = Depends(require(Perm.CATALOG_READ)),
                       manufacturer_id: uuid.UUID | None = None,
                       device_type: DeviceType | None = None) -> list[DeviceModelOut]:
    return [DeviceModelOut.model_validate(m)
            for m in service.list_device_models(db, manufacturer_id, device_type)]


@catalog_router.post("/device-models", response_model=DeviceModelOut,
                     status_code=status.HTTP_201_CREATED)
def create_device_model(body: DeviceModelCreate, request: Request,
                        db: DbSession,
                        user: CurrentUser = Depends(require(Perm.CATALOG_MANAGE)),
                        ) -> DeviceModelOut:
    return DeviceModelOut.model_validate(service.create_device_model(db, body, user, request))


@router.post("", response_model=DeviceOut, status_code=status.HTTP_201_CREATED)
def register_device(body: DeviceCreate, request: Request, db: DbSession,
                    user: CurrentUser = Depends(require(Perm.DEVICE_CREATE))) -> DeviceOut:
    """Register a generator or lead. Serial number is encrypted; only last 4 are returned."""
    return service.to_out(service.register_device(db, body, user, request))


@router.get("", response_model=list[DeviceOut])
def list_devices(request: Request, db: DbSession,
                 user: CurrentUser = Depends(require(Perm.DEVICE_READ)),
                 patient_id: uuid.UUID | None = None,
                 serial_number: str | None = Query(None, max_length=64),
                 status: DeviceStatus | None = None) -> list[DeviceOut]:
    return [service.to_out(d) for d in service.list_devices(
        db, user, request, patient_id=patient_id, serial_number=serial_number, status=status)]


@router.get("/{device_id}", response_model=DeviceOut)
def get_device(device_id: uuid.UUID, request: Request, db: DbSession,
               user: CurrentUser = Depends(require(Perm.DEVICE_READ))) -> DeviceOut:
    return service.to_out(service.read_device(db, user, device_id, request))


@router.post("/{device_id}/assign", response_model=DeviceOut)
def assign_device(device_id: uuid.UUID, body: DeviceAssign, request: Request,
                  db: DbSession,
                  user: CurrentUser = Depends(require(Perm.DEVICE_UPDATE))) -> DeviceOut:
    """Link an unassigned device to a patient (implant)."""
    return service.to_out(service.assign_device(db, user, device_id, body, request))


@router.post("/{device_id}/explant", response_model=DeviceOut)
def explant_device(device_id: uuid.UUID, body: DeviceExplant, request: Request,
                   db: DbSession,
                   user: CurrentUser = Depends(require(Perm.DEVICE_UPDATE))) -> DeviceOut:
    return service.to_out(service.explant_device(db, user, device_id, body, request))
