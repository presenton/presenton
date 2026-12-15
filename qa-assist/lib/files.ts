import JSZip from "jszip";
import { PDFDocument } from "pdf-lib";

function expectMagic(buf: Buffer, magic: string, what: string) {
  const head = buf.subarray(0, magic.length).toString("latin1");
  if (head !== magic) throw new Error(`not a ${what} file (starts with ${JSON.stringify(head)})`);
}

/** Slide count, embedded media count and every `typeface` used in slide XML. */
export async function inspectPptx(buf: Buffer) {
  expectMagic(buf, "PK\u0003\u0004", "PPTX (zip)");
  const zip = await JSZip.loadAsync(buf);
  const names = Object.keys(zip.files);
  const slides = names.filter((n) => /^ppt\/slides\/slide\d+\.xml$/.test(n));
  const media = names.filter((n) => n.startsWith("ppt/media/") && !zip.files[n].dir);
  const fontNames = new Set<string>();
  for (const s of slides) {
    const xml = await zip.file(s)!.async("string");
    for (const m of xml.matchAll(/typeface="([^"]+)"/g)) fontNames.add(m[1]);
  }
  return { slideCount: slides.length, mediaCount: media.length, fontNames };
}

export async function inspectPdf(buf: Buffer) {
  expectMagic(buf, "%PDF", "PDF");
  const doc = await PDFDocument.load(buf);
  return { pageCount: doc.getPageCount() };
}
