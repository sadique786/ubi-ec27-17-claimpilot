import { useState, type FormEvent } from "react";
import { addPhoto } from "../api/client";
import { MEDIA_TYPES, type ClaimPhotos, type MediaType, type Photo } from "../api/types";
import { useApi, useSubmit } from "../api/useApi";
import { formatDateTime, formatSize } from "../format";
import { RequestState } from "./RequestState";

const MAX_BYTES = 10 * 1024 * 1024; // the API's limits
const MAX_PHOTOS = 10;

// The details of a claim's photos. A chosen file is read here, only to calculate its
// checksum. It is never sent.
export function PhotosPanel({ claimId, onAdded }: { claimId: string; onAdded: () => void }) {
  const path = `/claims/${encodeURIComponent(claimId)}/photos`;
  const { state, retry, refresh } = useApi<ClaimPhotos>(path);

  return (
    <section className="panel" aria-label="Photos">
      <h2>Photos</h2>
      <p className="small">
        Only these details are saved: name, type, size, checksum and caption. The photo itself is
        not stored in this prototype.
      </p>
      <RequestState state={state} what="photos" onRetry={retry} />
      {state.kind === "ready" && (
        <>
          <PhotoTable photos={state.data.items} />
          {state.data.items.length < MAX_PHOTOS ? (
            <PhotoForm
              claimId={claimId}
              onAdded={() => {
                refresh();
                onAdded();
              }}
            />
          ) : (
            <p>This claim has {MAX_PHOTOS} photos, which is the most it can have.</p>
          )}
        </>
      )}
    </section>
  );
}

function PhotoTable({ photos }: { photos: Photo[] }) {
  if (photos.length === 0) {
    return <p>No photos yet.</p>;
  }
  return (
    <table className="cards photos">
      <thead>
        <tr>
          <th>Name</th>
          <th>Caption</th>
          <th>Type</th>
          <th className="num">Size</th>
          <th>Added</th>
        </tr>
      </thead>
      <tbody>
        {photos.map((photo) => (
          <tr key={photo.id}>
            <th scope="row">{photo.file_name}</th>
            <td data-label="Caption">{photo.caption ?? "–"}</td>
            <td data-label="Type">{typeName(photo.media_type)}</td>
            <td data-label="Size" className="num">
              {formatSize(photo.size_bytes)}
            </td>
            <td data-label="Added">
              {formatDateTime(photo.added_at)} by {photo.added_by}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function PhotoForm({ claimId, onAdded }: { claimId: string; onAdded: () => void }) {
  const { busy, error, submit } = useSubmit();
  const [problem, setProblem] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = (form.elements.namedItem("photo") as HTMLInputElement).files?.[0];
    const found = problemOf(file);
    setProblem(found);
    if (file === undefined || found !== null) return;
    const caption = String(new FormData(form).get("caption") ?? "").trim();
    const failure = await submit(async (token) =>
      addPhoto(token, claimId, {
        file_name: file.name,
        media_type: file.type as MediaType,
        size_bytes: file.size,
        sha256: await sha256(file),
        caption: caption || null,
      }),
    );
    if (failure === null) {
      form.reset();
      onAdded();
    }
  }

  return (
    <form className="photo-form" onSubmit={(e) => void handleSubmit(e)}>
      <fieldset disabled={busy} className="field">
        <label>
          Photo (JPEG, PNG or WebP, up to 10 MB)
          <input type="file" name="photo" accept={MEDIA_TYPES.join(",")} />
        </label>
        <label>
          Caption (optional)
          <input name="caption" maxLength={200} />
        </label>
        <div>
          <button type="submit">Add details</button>
        </div>
      </fieldset>
      {(problem !== null || error !== null) && (
        <div role="alert" className="error">
          <p>{problem ?? error?.message}</p>
          {problem === null &&
            error?.details.map((detail) => <p key={detail.field}>{detail.problem}</p>)}
          {problem === null && error?.requestId && (
            <p className="small">Request ID: {error.requestId}</p>
          )}
        </div>
      )}
    </form>
  );
}

// Checked before the file is read. The server checks the same limits again.
function problemOf(file: File | undefined): string | null {
  if (file === undefined) return "Choose a photo first.";
  if (!MEDIA_TYPES.includes(file.type as MediaType)) {
    return "This is not a JPEG, PNG or WebP file.";
  }
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_BYTES) return "This file is larger than 10 MB.";
  // Browsers offer the checksum only on localhost and on pages with HTTPS.
  if (!window.isSecureContext) return "Photos can be added only on localhost or with HTTPS.";
  return null;
}

async function sha256(file: File): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

// "image/jpeg" -> "JPEG"
function typeName(type: MediaType): string {
  return { "image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WebP" }[type];
}
