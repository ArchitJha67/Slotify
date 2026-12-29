import asyncio
import shutil
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile, status

from app.config import settings

CERTIFICATE_DIR = settings.storage_dir / "certificates"


##   Validate file type
async def validate_certificate(file: UploadFile)-> None:
    # Validate file extension
    if not file.filename or Path(file.filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF files are allowed",
        )

    # Validate MIME type
    if file.content_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Invalid file content type",
        )

    # Validate file size
    if file.size is None or file.size==0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty or unreadable file"
        )

    if file.size > settings.max_certificate_size:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="File is larger than 5MB"
        )

    # validate pdf signature
    signature = await file.read(5)           # Many file formats begin with a recognisable sequence of bytes known as magic bytes or a file signature.
#                                               for a pdf the signature starts with -->  %PDF-
    await file.seek(0)  # reset the cursor back to initial 0 position

    if signature != b"%PDF-":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Invalid pdf or file signature"
        )

##    Save File
async def save_certificate(file: UploadFile)-> str:
    await validate_certificate(file)

    filename = f"{uuid4()}.pdf"

    file_path = CERTIFICATE_DIR / filename

    await asyncio.to_thread(
        CERTIFICATE_DIR.mkdir,
        parents=True,    # Creates missing parent directories
        exist_ok=True,   # Avoids an error if directory already exists
    )

    await asyncio.to_thread(
        _write_certificate,
        file,
        file_path,
    )

    return f"certificates/{filename}"

def _write_certificate(file: UploadFile, file_path: Path) -> None:
    with file_path.open("xb") as destination:
        try:
            shutil.copyfileobj(file.file, destination)  # copies in chunks instead of loading the whole file into memory
        except OSError:
            destination.close()
            file_path.unlink(missing_ok=True)
            raise


##   Delete File
async def delete_certificate(certificate_path: str) -> None:
    filename = Path(certificate_path).name

    try:
        certificate_id = UUID(Path(filename).stem)
    except ValueError:
        raise ValueError("Invalid certificate path") from None

    if certificate_path != f"certificates/{certificate_id}.pdf":
        raise ValueError("Invalid certificate path")

    file_path = CERTIFICATE_DIR / filename

    await asyncio.to_thread(
        file_path.unlink,        # deletes the file with no error if its already gone
        missing_ok=True,
    )