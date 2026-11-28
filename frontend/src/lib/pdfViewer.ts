// Draws a PDF onto canvases with PDF.js. Pages are canvases, so there is no
// built-in download, print, or save control to show.

import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

const RENDER_SCALE = 1.5;

export async function renderPdf(
  container: HTMLElement,
  data: ArrayBuffer,
): Promise<number> {
  container.replaceChildren();
  const document = await pdfjs.getDocument({ data: new Uint8Array(data) })
    .promise;

  for (let number = 1; number <= document.numPages; number += 1) {
    const page = await document.getPage(number);
    const viewport = page.getViewport({ scale: RENDER_SCALE });
    const canvas = window.document.createElement("canvas");
    canvas.width = viewport.width;
    canvas.height = viewport.height;
    canvas.style.width = "100%";
    canvas.style.height = "auto";
    canvas.style.display = "block";
    canvas.style.marginBottom = "12px";
    const context = canvas.getContext("2d");
    if (context) {
      await page.render({ canvasContext: context, viewport, canvas }).promise;
    }
    container.appendChild(canvas);
  }
  return document.numPages;
}
