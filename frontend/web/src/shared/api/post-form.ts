import { ApiError } from "./api-error";

export type FormUpload = {
  readonly url: string;
  // Sent before the file, which S3 wants last.
  readonly fields: Readonly<Record<string, string>>;
  readonly file: File;
  // How much has been sent, from 0 to 1.
  readonly onProgress: (sent: number) => void;
};

// Sends a file as a multipart form to another origin and answers with the HTTP
// status. XMLHttpRequest, because `fetch` can't report how far an upload has got.
// Rejects only with an ApiError.
export function postForm({ url, fields, file, onProgress }: FormUpload): Promise<number> {
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) {
    form.append(name, value);
  }
  form.append("file", file);

  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.upload.addEventListener("progress", ({ loaded, total }) => {
      onProgress(total === 0 ? 0 : loaded / total);
    });
    request.addEventListener("load", () => {
      resolve(request.status);
    });
    // The network, or a policy of this page's: the browser doesn't say which.
    request.addEventListener("error", () => {
      reject(new ApiError({ kind: "Unavailable" }));
    });
    request.open("POST", url);
    request.send(form);
  });
}
