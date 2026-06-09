import os
import uuid
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from extensions import db
from models import Folder, GalleryImage

bp = Blueprint("gallery", __name__, url_prefix="/galleries")

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def _allowed_file(filename: str) -> bool:
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def _folder_disk_path(user_id: int, folder_id: int) -> str:
    root = current_app.config["UPLOAD_FOLDER"]
    return os.path.join(root, str(user_id), str(folder_id))


def _get_owned_folder(folder_id: int) -> Folder:
    folder = Folder.query.get_or_404(folder_id)
    if folder.user_id != current_user.id:
        abort(403)
    return folder


@bp.route("", methods=["GET", "POST"])
@login_required
def list_folders():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("Folder name is required.", "error")
        elif len(name) > 200:
            flash("Folder name is too long.", "error")
        elif Folder.query.filter_by(user_id=current_user.id, name=name).first():
            flash("You already have a folder with that name.", "error")
        else:
            f = Folder(user_id=current_user.id, name=name)
            db.session.add(f)
            db.session.commit()
            disk = _folder_disk_path(current_user.id, f.id)
            os.makedirs(disk, exist_ok=True)
            flash("Folder created.", "success")
            return redirect(url_for("gallery.folder_gallery", folder_id=f.id))

    folders = (
        Folder.query.filter_by(user_id=current_user.id)
        .order_by(Folder.created_at.desc())
        .all()
    )
    return render_template("galleries.html", folders=folders)


@bp.route("/<int:folder_id>", methods=["GET", "POST"])
@login_required
def folder_gallery(folder_id: int):
    folder = _get_owned_folder(folder_id)

    if request.method == "POST":
        files = request.files.getlist("images")
        files = [f for f in files if f and f.filename]
        if not files:
            flash("Choose at least one image file.", "error")
        else:
            disk = _folder_disk_path(current_user.id, folder_id)
            os.makedirs(disk, exist_ok=True)
            added = 0
            for upload in files:
                if not _allowed_file(upload.filename):
                    flash(f"Skipped (not an image): {upload.filename}", "info")
                    continue
                ext = Path(upload.filename).suffix.lower() or ".jpg"
                stored = f"{uuid.uuid4().hex}{ext}"
                safe_original = secure_filename(upload.filename) or "image"
                path = os.path.join(disk, stored)
                upload.save(path)
                img = GalleryImage(
                    folder_id=folder_id,
                    stored_filename=stored,
                    original_name=safe_original[:250],
                )
                db.session.add(img)
                added += 1
            db.session.commit()
            if added:
                flash(f"Added {added} image(s).", "success")
            return redirect(url_for("gallery.folder_gallery", folder_id=folder_id))

    images = folder.images.order_by(GalleryImage.created_at.asc()).all()
    all_folders = (
        Folder.query.filter_by(user_id=current_user.id)
        .order_by(Folder.created_at.desc())
        .all()
    )
    return render_template(
        "folder_gallery.html",
        folder=folder,
        images=images,
        all_folders=all_folders,
    )


@bp.route("/<int:folder_id>/delete", methods=["POST"])
@login_required
def delete_folder(folder_id: int):
    folder = _get_owned_folder(folder_id)
    
    # Delete all images in the folder from disk
    try:
        disk = _folder_disk_path(current_user.id, folder_id)
        for image in folder.images:
            file_path = os.path.join(disk, image.stored_filename)
            if os.path.exists(file_path):
                os.remove(file_path)
        
        # Delete the folder directory
        if os.path.exists(disk):
            os.rmdir(disk)
    except Exception:
        pass  # Continue even if file deletion fails
    
    # Delete from database (cascade delete will handle images)
    db.session.delete(folder)
    db.session.commit()
    
    flash("Folder and all its images deleted successfully.", "success")
    return redirect(url_for("gallery.list_folders"))


@bp.route("/<int:folder_id>/rename", methods=["POST"])
@login_required
def rename_folder(folder_id: int):
    folder = _get_owned_folder(folder_id)
    
    new_name = (request.form.get("name") or "").strip()
    if not new_name:
        flash("Folder name is required.", "error")
    elif len(new_name) > 200:
        flash("Folder name is too long.", "error")
    else:
        # Check if name already exists for this user (excluding current folder)
        existing = Folder.query.filter_by(user_id=current_user.id, name=new_name).filter(Folder.id != folder_id).first()
        if existing:
            flash("You already have a folder with that name.", "error")
        else:
            folder.name = new_name
            db.session.commit()
            flash("Folder renamed successfully.", "success")
    
    return redirect(url_for("gallery.folder_gallery", folder_id=folder_id))


@bp.route("/<int:folder_id>/bulk-delete", methods=["POST"])
@login_required
def bulk_delete_images(folder_id: int):
    folder = _get_owned_folder(folder_id)
    
    image_ids = request.form.getlist("image_ids")
    if not image_ids:
        flash("No images selected for deletion.", "error")
        return redirect(url_for("gallery.folder_gallery", folder_id=folder_id))
    
    deleted_count = 0
    for image_id in image_ids:
        try:
            image_id = int(image_id)
            image = GalleryImage.query.get(image_id)
            
            if image and image.folder_id == folder_id:
                # Delete the actual file from disk
                try:
                    disk = _folder_disk_path(current_user.id, folder_id)
                    file_path = os.path.join(disk, image.stored_filename)
                    if os.path.exists(file_path):
                        os.remove(file_path)
                except Exception:
                    pass  # Continue even if file deletion fails
                
                # Delete from database
                db.session.delete(image)
                deleted_count += 1
        except (ValueError, AttributeError):
            continue  # Skip invalid image IDs
    
    if deleted_count > 0:
        db.session.commit()
        flash(f"Successfully deleted {deleted_count} image(s).", "success")
    else:
        flash("No valid images were deleted.", "error")
    
    return redirect(url_for("gallery.folder_gallery", folder_id=folder_id))


@bp.route("/<int:folder_id>/image/<int:image_id>/delete", methods=["POST"])
@login_required
def delete_image(folder_id: int, image_id: int):
    folder = _get_owned_folder(folder_id)
    image = GalleryImage.query.get_or_404(image_id)
    
    if image.folder_id != folder_id:
        abort(404)
    
    # Delete the actual file from disk
    try:
        disk = _folder_disk_path(current_user.id, folder_id)
        file_path = os.path.join(disk, image.stored_filename)
        if os.path.exists(file_path):
            os.remove(file_path)
    except Exception:
        pass  # Continue even if file deletion fails
    
    # Delete from database
    db.session.delete(image)
    db.session.commit()
    
    flash("Image deleted successfully.", "success")
    return redirect(url_for("gallery.folder_gallery", folder_id=folder_id))


@bp.route("/<int:folder_id>/image/<int:image_id>")
@login_required
def view_image(folder_id: int, image_id: int):
    folder = _get_owned_folder(folder_id)
    image = GalleryImage.query.get_or_404(image_id)
    
    if image.folder_id != folder_id:
        abort(404)
    
    # Get all images in the folder for navigation
    images = folder.images.order_by(GalleryImage.created_at.asc()).all()
    image_positions = {img.id: idx for idx, img in enumerate(images)}
    current_position = image_positions[image_id]
    
    # Get previous and next image IDs
    prev_image = images[current_position - 1] if current_position > 0 else None
    next_image = images[current_position + 1] if current_position < len(images) - 1 else None
    
    return render_template(
        "image_view.html",
        folder=folder,
        image=image,
        prev_image=prev_image,
        next_image=next_image,
        current_position=current_position + 1,
        total_images=len(images)
    )


@bp.route("/media/<int:user_id>/<int:folder_id>/<path:filename>")
@login_required
def serve_media(user_id: int, folder_id: int, filename: str):
    if user_id != current_user.id:
        abort(403)
    folder = Folder.query.get_or_404(folder_id)
    if folder.user_id != current_user.id:
        abort(403)
    if not GalleryImage.query.filter_by(folder_id=folder_id, stored_filename=filename).first():
        abort(404)
    disk = _folder_disk_path(user_id, folder_id)
    return send_from_directory(disk, filename)
