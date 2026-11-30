import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type DragEvent, type ReactElement } from "react";
import { useNavigate } from "react-router";

import { uploadInvoice } from "../api";

const ACCEPTED = ".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg";

/**
 * Drag-and-drop upload. The file is stored by the existing upload call,
 * then the invoice page opens. The dialog does not extract or verify fields.
 */
export function UploadDialog({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}): ReactElement | null {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!open) {
    return null;
  }
  function choose(selected: File | undefined): void {
    if (!selected) {
      return;
    }
    const name = selected.name.toLowerCase();
    const allowed =
      name.endsWith(".pdf") ||
      name.endsWith(".png") ||
      name.endsWith(".jpg") ||
      name.endsWith(".jpeg");
    if (!allowed) {
      setError("Choose a PDF, PNG, or JPEG.");
      setFile(null);
      return;
    }
    setError("");
    setFile(selected);
  }
  function onDrop(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setOver(false);
    choose(event.dataTransfer.files[0]);
  }
  async function onUpload(): Promise<void> {
    if (!file) {
      setError("Choose a PDF, PNG, or JPEG.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const created = await uploadInvoice(file);
      await queryClient.invalidateQueries({ queryKey: ["invoices"] });
      onClose();
      setFile(null);
      navigate(`/invoices/${created.id}`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Upload failed.");
      setBusy(false);
    }
  }
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onClose} />
      <div className="ledger-dialog" role="dialog" aria-modal="true" aria-labelledby="upload-title">
        <h2 id="upload-title">Upload an invoice</h2>
        <p className="ledger-note">One PDF, PNG, or JPEG. The file is checked on the server.</p>
        <div
          className={over ? "ledger-drop is-over" : "ledger-drop"}
          onDragOver={(event) => {
            event.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
        >
          <p>
            {file
              ? file.name
              : over
                ? "Drop the file here"
                : "Drop the invoice here, or choose a file"}
          </p>
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED}
            hidden
            onChange={(event) => choose(event.target.files?.[0])}
          />
          <button
            className="ledger-button-quiet"
            type="button"
            onClick={() => inputRef.current?.click()}
          >
            Choose file
          </button>
        </div>
        {error ? <p className="ledger-alert">{error}</p> : null}
        <div className="ledger-actions">
          <button
            className="ledger-button"
            type="button"
            disabled={!file || busy}
            onClick={() => void onUpload()}
          >
            {busy ? "Uploading" : "Upload"}
          </button>
          <button className="ledger-button-quiet" type="button" disabled={busy} onClick={onClose}>
            Cancel
          </button>
        </div>
      </div>
    </>
  );
}
