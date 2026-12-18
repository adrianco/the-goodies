"""
Backup and Restore API endpoints.

Provides endpoints for creating, listing, and restoring database backups.
All endpoints require admin authentication. Also includes endpoints for
managing the automated backup scheduler.
"""

from fastapi import APIRouter, HTTPException, Depends, status
from pydantic import BaseModel, Field
from typing import List, Optional, Dict

from ...backup import BackupService
from ...backup_scheduler import get_scheduler
from .auth import require_admin


# Initialize router
router = APIRouter(prefix="/backup", tags=["backup"])

# Initialize backup service
backup_service = BackupService()


# Request/Response models
class CreateBackupRequest(BaseModel):
    """Request to create a new backup."""
    description: Optional[str] = Field(None, description="Optional description for the backup")


class BackupInfo(BaseModel):
    """Backup metadata information."""
    backup_id: str
    created_at: str
    description: str
    size_bytes: int
    checksum: str
    integrity_ok: bool
    error: Optional[str] = None


class CreateBackupResponse(BaseModel):
    """Response after creating a backup."""
    backup_id: str
    message: str
    size_bytes: int


class RestoreBackupRequest(BaseModel):
    """Request to restore from a backup."""
    verify_checksum: bool = Field(True, description="Whether to verify backup integrity before restore")


class RestoreBackupResponse(BaseModel):
    """Response after restoring a backup."""
    message: str
    backup_id: str
    warning: Optional[str] = None


class SchedulerStatusResponse(BaseModel):
    """Backup scheduler status information."""
    enabled: bool
    running: bool
    interval_hours: int
    retention_days: int
    max_count: int
    next_backup: Optional[str] = None
    next_cleanup: Optional[str] = None


class TriggerBackupResponse(BaseModel):
    """Response after manually triggering a backup."""
    backup_id: str
    message: str


@router.post("/create", response_model=CreateBackupResponse, status_code=status.HTTP_201_CREATED)
async def create_backup(
    request: CreateBackupRequest,
    token_data: Dict = Depends(require_admin)
):
    """
    Create a full database backup including all BLOBs.

    This endpoint creates a complete backup of the FunkyGibbon database,
    including all binary data (images, PDFs, etc.) stored in BLOB fields.

    **Authentication:** Requires admin token

    **Returns:**
    - backup_id: Unique identifier for the backup
    - message: Success message
    - size_bytes: Size of the backup file
    """
    try:
        backup_id = await backup_service.create_backup(description=request.description)

        # Get backup info to return size
        backup_info = await backup_service.get_backup_info(backup_id)

        # get_backup_info returns None (metadata missing) or an error dict
        # without size_bytes (metadata unreadable). Either way the backup's
        # integrity is unknown: report that, naming the backup.
        if not backup_info or "size_bytes" not in backup_info:
            reason = (backup_info or {}).get("error", "metadata file missing")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Backup {backup_id} was written but its metadata "
                       f"could not be read back: {reason}"
            )

        return CreateBackupResponse(
            backup_id=backup_id,
            message="Backup created successfully",
            size_bytes=backup_info["size_bytes"]
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create backup: {str(e)}"
        )


@router.get("/list", response_model=List[BackupInfo])
async def list_backups(
    token_data: Dict = Depends(require_admin)
):
    """
    List all available backups.

    Returns a list of all backups with their metadata, including size,
    creation time, and integrity status.

    **Authentication:** Requires admin token

    **Returns:**
    List of backup metadata objects
    """
    try:
        backups = await backup_service.list_backups()
        return [BackupInfo(**backup) for backup in backups]

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list backups: {str(e)}"
        )


@router.get("/{backup_id}", response_model=BackupInfo)
async def get_backup_info(
    backup_id: str,
    token_data: Dict = Depends(require_admin)
):
    """
    Get detailed information about a specific backup.

    Returns metadata for the specified backup including size, checksum,
    and integrity validation status.

    **Authentication:** Requires admin token

    **Parameters:**
    - backup_id: The unique identifier of the backup

    **Returns:**
    Backup metadata object
    """
    try:
        backup_info = await backup_service.get_backup_info(backup_id)

        if backup_info is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Backup {backup_id} not found"
            )

        return BackupInfo(**backup_info)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get backup info: {str(e)}"
        )


@router.post("/{backup_id}/restore", response_model=RestoreBackupResponse)
async def restore_backup(
    backup_id: str,
    request: RestoreBackupRequest,
    token_data: Dict = Depends(require_admin)
):
    """
    Restore the database from a backup.

    **⚠️ WARNING:** This operation will replace the current database with
    the backup. The server should be restarted after restoration to ensure
    all connections are properly reset.

    **Authentication:** Requires admin token

    **Parameters:**
    - backup_id: The unique identifier of the backup to restore
    - verify_checksum: Whether to verify backup integrity (default: true)

    **Returns:**
    Success message with restoration details
    """
    try:
        await backup_service.restore_backup(
            backup_id=backup_id,
            verify_checksum=request.verify_checksum
        )

        return RestoreBackupResponse(
            message="Database restored successfully from backup",
            backup_id=backup_id,
            warning="Server restart recommended to ensure proper operation"
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to restore backup: {str(e)}"
        )


@router.delete("/{backup_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_backup(
    backup_id: str,
    token_data: Dict = Depends(require_admin)
):
    """
    Delete a backup and its metadata.

    **Authentication:** Requires admin token

    **Parameters:**
    - backup_id: The unique identifier of the backup to delete
    """
    try:
        await backup_service.delete_backup(backup_id)
        return None  # 204 No Content response

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete backup: {str(e)}"
        )


# Scheduler Management Endpoints

@router.get("/scheduler/status", response_model=SchedulerStatusResponse)
async def get_scheduler_status(
    token_data: Dict = Depends(require_admin)
):
    """
    Get the current status of the backup scheduler.

    Returns information about scheduler configuration, running state,
    and next scheduled backup times.

    **Authentication:** Requires admin token

    **Returns:**
    Scheduler status and configuration
    """
    try:
        scheduler = get_scheduler()
        status_info = scheduler.get_status()
        return SchedulerStatusResponse(**status_info)

    except RuntimeError as e:
        # Scheduler not initialized
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get scheduler status: {str(e)}"
        )


@router.post("/scheduler/trigger", response_model=TriggerBackupResponse, status_code=status.HTTP_201_CREATED)
async def trigger_backup_now(
    token_data: Dict = Depends(require_admin)
):
    """
    Manually trigger a backup immediately.

    Creates a backup outside of the normal schedule. Useful for
    creating a backup before risky operations.

    **Authentication:** Requires admin token

    **Returns:**
    Information about the created backup
    """
    try:
        scheduler = get_scheduler()
        backup_id = scheduler.trigger_backup_now()

        return TriggerBackupResponse(
            backup_id=backup_id,
            message="Backup triggered successfully"
        )

    except RuntimeError:
        # Scheduler not initialized - fall back to direct backup service
        try:
            backup_id = await backup_service.create_backup(
                description="Manually triggered backup"
            )
            return TriggerBackupResponse(
                backup_id=backup_id,
                message="Backup created successfully (scheduler not available)"
            )
        except Exception as backup_error:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create backup: {str(backup_error)}"
            )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to trigger backup: {str(e)}"
        )
