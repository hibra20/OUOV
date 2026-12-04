import { api } from './api';
import { exportSvg } from './map/mapScene';

let ownWindow = false;

/** In its own window (see backend desktop.py) there are no downloads; the program saves. */
export function saveThroughProgram(value: boolean) {
  ownWindow = value;
}

/** Hand a file to the user: the window asks where to put it, a browser downloads it. */
export async function download(blob: Blob, filename: string) {
  if (ownWindow) {
    await api.save(filename, blob);
    return;
  }
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

export async function exportPng(svg: SVGSVGElement, longest = 6000): Promise<Blob> {
  const { text, width, height } = exportSvg(svg);
  const factor = Math.min(2, longest / Math.max(width, height));
  const url = URL.createObjectURL(new Blob([text], { type: 'image/svg+xml' }));
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(width * factor);
    canvas.height = Math.round(height * factor);
    const context = canvas.getContext('2d')!;
    context.fillStyle = '#FFFFFF';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    return await new Promise((resolve, reject) =>
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('Das PNG konnte nicht erzeugt werden.'))), 'image/png'));
  } finally {
    URL.revokeObjectURL(url);
  }
}
