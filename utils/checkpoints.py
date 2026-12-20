"""Session checkpoints for restoring a prompt and Blender's global undo state together."""

import uuid
import bpy

from .history_manager import history_manager

_marks = {}
restoring = False


def clear():
    _marks.clear()


def _mark(token, title):
    scene = bpy.context.scene
    scene.kiln_undo_token = token
    try:
        if "FINISHED" not in bpy.ops.ed.undo_push(message=title):
            raise ValueError("Blender could not record the checkpoint.")
    finally:
        scene.kiln_undo_token = ""


def capture(message_id):
    context = bpy.context
    settings = context.preferences.edit
    if (
        not settings.use_global_undo
        or settings.undo_steps < 2
        or context.mode != "OBJECT"
        or bpy.app.is_job_running("RENDER")
        or not bpy.ops.ed.undo_push.poll()
    ):
        return False
    _mark(message_id, "Kiln • Before prompt")
    _marks[message_id] = (context.scene.session_uid, context.scene.kiln_current_chat_id)
    while len(_marks) > settings.undo_steps:
        _marks.pop(next(iter(_marks)))
    return True


def available(message_id):
    scene = bpy.context.scene
    return scene and _marks.get(message_id) == (
        scene.session_uid,
        scene.kiln_current_chat_id,
    )


def restore(message_id):
    """Called outside the overlay's event handler. Undo invalidates live RNA references."""
    global restoring
    context = bpy.context
    if not available(message_id):
        raise ValueError("No checkpoint in this file session. Chat unchanged.")
    if (
        restoring
        or context.mode != "OBJECT"
        or bpy.app.is_job_running("RENDER")
        or not context.preferences.edit.use_global_undo
    ):
        raise ValueError(
            "Finish rendering and use Object Mode with Global Undo enabled."
        )
    chat = context.scene.kiln_current_chat_id
    original = history_manager.snapshot_messages(context)
    index = next(
        (
            i
            for i, m in enumerate(original)
            if m["chat_id"] == chat
            and m["message_id"] == message_id
            and m["role"] == "user"
        ),
        None,
    )
    if index is None:
        raise ValueError("The selected message is no longer in this chat.")
    draft = original[index]["content"]
    kept = original[:index] + [m for m in original[index:] if m["chat_id"] != chat]
    backup = uuid.uuid4().hex
    steps = 0
    restoring = True
    try:
        _mark(backup, "Kiln • Before revert")
        try:
            while context.scene.kiln_undo_token != message_id:
                if (
                    steps > context.preferences.edit.undo_steps + 1
                    or not bpy.ops.ed.undo.poll()
                    or "FINISHED" not in bpy.ops.ed.undo()
                ):
                    _marks.pop(message_id, None)
                    raise ValueError(
                        "Blender no longer has this checkpoint. Chat unchanged."
                    )
                steps += 1
            if not available(message_id):
                raise ValueError("The checkpoint belongs to another scene or chat.")
            context.scene.kiln_undo_token = ""
            history_manager.replace_messages(context, kept)
            if history_manager.snapshot_messages(
                context
            ) != kept or not history_manager._persist(context):
                raise ValueError("Could not save the reverted conversation.")
        except Exception:
            try:
                for _ in range(steps):
                    if context.scene.kiln_undo_token == backup:
                        break
                    if not bpy.ops.ed.redo.poll() or "FINISHED" not in bpy.ops.ed.redo():
                        raise RuntimeError(
                            "Blender could not redo all steps. Inspect the Undo History."
                        )
            finally:
                context.scene.kiln_undo_token = ""
                context.scene.kiln_current_chat_id = chat
                history_manager.replace_messages(context, original)
            raise
        # Any later marks, including marks in other chats, belong to the old branch.
        keys = list(_marks)
        for key in keys[keys.index(message_id) :]:
            _marks.pop(key, None)
        context.scene.kiln_current_text_input = draft
        history_manager.save_unsent_text(context, chat, draft)
        return draft
    finally:
        restoring = False
