#!/usr/bin/env node
/**
 * Export fidelity report.
 *
 * Renders a self-contained fixture deck (HTML table, canvas chart, photos,
 * inline SVG diagram, CSS-grid table) and exports it through the same
 * presentation-export runner the app uses, then inspects the resulting PPTX:
 *
 *   - which slide elements stayed native (a:tbl / p:sp / p:graphicFrame)
 *     and which ones were rasterized into p:pic images,
 *   - the pixel size of every embedded media file and the effective DPI of the
 *     frame it is placed in,
 *   - whether a photo's original bytes survived into ppt/media.
 *
 * Usage: node scripts/export-fidelity-report.mjs [--out <directory>] [--chrome <path>]
 */

import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import fs from "node:fs/promises";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const exportDirectory = path.join(repoRoot, "presentation-export");
const runnerPath = path.join(exportDirectory, "runner.mjs");
const EMU_PER_INCH = 914400;
const PHOTO_SIZE = { width: 2400, height: 1600 };
const EXPORT_TIMEOUT_MS = 300_000;

function parseArguments(argv) {
  const options = {
    outDirectory: path.join(os.tmpdir(), "presenton-export-fidelity"),
    chromePath: process.env.PUPPETEER_EXECUTABLE_PATH?.trim() || undefined,
  };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--out") {
      options.outDirectory = path.resolve(argv[++index] ?? "");
    } else if (argument === "--chrome") {
      options.chromePath = argv[++index];
    } else if (argument === "--help" || argument === "-h") {
      console.log("Usage: node scripts/export-fidelity-report.mjs [--out <directory>] [--chrome <path>]");
      process.exit(0);
    } else {
      throw new Error(`Unknown argument: ${argument}`);
    }
  }
  return options;
}

function findBrowser() {
  const candidates = {
    win32: [
      "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
      "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
      "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
      "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
    ],
    darwin: [
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ],
    linux: ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"],
  };
  return (candidates[process.platform] ?? []).find((candidate) => existsSync(candidate));
}

function loadExportCoreDependency(name) {
  const requireFromExport = createRequire(path.join(exportDirectory, "runner.mjs"));
  return requireFromExport(name);
}

/**
 * Bundles and imports the app's smart-slide export normalizer
 * (`servers/nextjs/lib/smart-slide-export-html.ts`) so the fixture goes through
 * the same HTML rewrite the export page applies to v1 slides.
 */
async function loadSmartSlideNormalizer() {
  const nextjsRequire = createRequire(path.join(repoRoot, "servers/nextjs/package.json"));
  const esbuild = nextjsRequire("esbuild");
  const bundleDirectory = await fs.mkdtemp(path.join(os.tmpdir(), "presenton-fidelity-normalizer-"));
  const bundlePath = path.join(bundleDirectory, "smart-slide-export-html.mjs");
  await esbuild.build({
    entryPoints: [path.join(repoRoot, "servers/nextjs/lib/smart-slide-export-html.ts")],
    outfile: bundlePath,
    bundle: true,
    platform: "node",
    format: "esm",
    logLevel: "silent",
  });
  const module = await import(pathToFileURL(bundlePath).href);
  return module.normalizeSmartSlideHtmlForExport;
}

/** Builds a deterministic 2400x1600 photo so the report can prove whether the original bytes survived. */
async function createSourcePhoto(sharp) {
  const { width, height } = PHOTO_SIZE;
  const svg = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}">`,
    '<defs><linearGradient id="sky" x1="0" y1="0" x2="1" y2="1">',
    '<stop offset="0" stop-color="#0ea5e9"/><stop offset="1" stop-color="#f59e0b"/>',
    "</linearGradient></defs>",
    `<rect width="${width}" height="${height}" fill="url(#sky)"/>`,
    `<circle cx="${width * 0.72}" cy="${height * 0.3}" r="220" fill="#fef3c7"/>`,
    `<path d="M0 ${height} L${width * 0.32} ${height * 0.42} L${width * 0.55} ${height} Z" fill="#1e293b"/>`,
    `<path d="M${width * 0.38} ${height} L${width * 0.7} ${height * 0.5} L${width} ${height} Z" fill="#334155"/>`,
    `<rect x="40" y="40" width="360" height="90" fill="#0f172a" opacity="0.75"/>`,
    '<text x="60" y="100" font-family="Arial, Helvetica, sans-serif" font-size="48" fill="#ffffff">2400x1600</text>',
    "</svg>",
  ].join("");
  return sharp(Buffer.from(svg)).png({ compressionLevel: 9 }).toBuffer();
}

function renderFixtureHtml({ photoUrl, normalize = (value) => value }) {
  const FONT = "font-family:Arial,Helvetica,sans-serif";
  const heading = (text) =>
    `<div style="position:absolute;left:80px;top:44px;${FONT};font-size:28px;font-weight:700;color:#0f172a">${text}</div>`;

  const htmlTable = [
    '<table style="position:absolute;left:80px;top:120px;width:1120px;border-collapse:collapse;',
    `${FONT};font-size:20px;color:#0f172a">`,
    '<thead><tr style="background-color:#1d4ed8;color:#ffffff">',
    '<th style="border:1px solid #93c5fd;padding:12px 16px;text-align:left;font-weight:700">City</th>',
    '<th style="border:1px solid #93c5fd;padding:12px 16px;text-align:left;font-weight:700">Bike lanes (km)</th>',
    '<th style="border:1px solid #93c5fd;padding:12px 16px;text-align:left;font-weight:700">Modal share (%)</th>',
    '<th style="border:1px solid #93c5fd;padding:12px 16px;text-align:left;font-weight:700">Rank</th>',
    "</tr></thead><tbody>",
    ...[
      ["Amsterdam", "767", "36", "1"],
      ["Copenhagen", "546", "28", "2"],
      ["Berlin", "620", "18", "3"],
      ["Paris", "480", "15", "4"],
      ["Vienna", "412", "11", "5"],
    ].map(
      ([city, lanes, share, rank], index) =>
        `<tr style="background-color:${index % 2 === 0 ? "#eff6ff" : "#ffffff"}">` +
        `<td style="border:1px solid #cbd5e1;padding:12px 16px">${city}</td>` +
        `<td style="border:1px solid #cbd5e1;padding:12px 16px">${lanes}</td>` +
        `<td style="border:1px solid #cbd5e1;padding:12px 16px">${share}</td>` +
        `<td style="border:1px solid #cbd5e1;padding:12px 16px">${rank}</td></tr>`,
    ),
    "</tbody></table>",
  ].join("");

  const canvasChart = [
    // Backing store is 2x the CSS box, matching the app after the chart
    // injection sets `devicePixelRatio = 2`.
    '<canvas id="fidelity-chart" width="1120" height="640" ',
    'style="position:absolute;left:120px;top:160px;width:560px;height:320px;background-color:#ffffff"></canvas>',
    "<script>(function () {",
    "var canvas = document.getElementById('fidelity-chart');",
    "var ctx = canvas.getContext('2d');",
    "ctx.scale(2, 2);",
    "ctx.fillStyle = '#1d4ed8';",
    "ctx.fillRect(40, 120, 60, 180);",
    "ctx.fillRect(140, 60, 60, 240);",
    "ctx.fillRect(240, 160, 60, 140);",
    "ctx.fillStyle = '#0f172a';",
    "ctx.font = '700 20px Arial, Helvetica, sans-serif';",
    "ctx.fillText('Canvas chart (devicePixelRatio 2)', 40, 32);",
    "})();</script>",
    '<div style="position:absolute;left:760px;top:160px;width:400px;font:16px Arial,Helvetica,sans-serif;color:#334155">',
    "Canvas backing store is 1120x640 for a 560x320 CSS box (devicePixelRatio 2), the same way Chart.js renders after the smart-chart injection.",
    "</div>",
  ].join("");

  const photos = [
    `<img src="${photoUrl}" alt="rounded photo" style="position:absolute;left:80px;top:180px;width:480px;height:320px;`,
    'object-fit:cover;border-radius:16px" />',
    `<img src="${photoUrl}" alt="plain photo" style="position:absolute;left:680px;top:180px;width:480px;height:320px;`,
    'object-fit:cover" />',
  ].join("");

  const svgDiagram = [
    '<svg width="420" height="300" viewBox="0 0 420 300" style="position:absolute;left:80px;top:180px">',
    '<rect x="0" y="0" width="420" height="300" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2"/>',
    '<rect x="30" y="40" width="120" height="70" fill="#0ea5e9" stroke="#0369a1" stroke-width="2"/>',
    '<rect x="270" y="40" width="120" height="70" fill="#f59e0b" stroke="#b45309" stroke-width="2"/>',
    '<rect x="150" y="190" width="120" height="70" fill="#10b981" stroke="#047857" stroke-width="2"/>',
    '<path d="M150 75 L270 75" stroke="#0f172a" stroke-width="3" fill="none"/>',
    '<path d="M210 110 L210 190" stroke="#0f172a" stroke-width="3" fill="none"/>',
    '<text x="90" y="82" font-family="Arial, Helvetica, sans-serif" font-size="18" fill="#ffffff">Source</text>',
    '<text x="330" y="82" font-family="Arial, Helvetica, sans-serif" font-size="18" fill="#ffffff">Draft</text>',
    '<text x="210" y="232" font-family="Arial, Helvetica, sans-serif" font-size="18" fill="#ffffff">Review</text>',
    "</svg>",
  ].join("");

  const scaledCard = [
    '<div style="position:absolute;left:640px;top:180px;width:520px;height:320px;transform:scale(0.85);',
    "transform-origin:left top;background-image:linear-gradient(135deg,#312e81,#7c3aed);border-radius:24px;",
    'padding:32px;box-sizing:border-box">',
    `<div style="${FONT};font-size:26px;font-weight:700;color:#ffffff">Scaled gradient card</div>`,
    `<div style="${FONT};font-size:18px;color:#e0e7ff;margin-top:12px">transform: scale(0.85) with a gradient background</div>`,
    "</div>",
  ].join("");

  const gridTableRows = [
    ["City", "Bike lanes (km)", "Modal share (%)", "Rank"],
    ["Amsterdam", "767", "36", "1"],
    ["Copenhagen", "546", "28", "2"],
    ["Berlin", "620", "18", "3"],
    ["Paris", "480", "15", "4"],
  ];
  const gridTable = [
    '<div style="position:absolute;left:80px;top:120px;width:1120px;display:grid;',
    `grid-template-columns:repeat(4,1fr);border:1px solid #cbd5e1;${FONT};font-size:20px;color:#0f172a">`,
    ...gridTableRows.map((row, rowIndex) =>
      row
        .map(
          (cell) =>
            `<div style="padding:12px 16px;border:1px solid #cbd5e1;` +
            (rowIndex === 0
              ? "background-color:#1d4ed8;color:#ffffff;font-weight:700"
              : `background-color:${rowIndex % 2 === 0 ? "#eff6ff" : "#ffffff"}`) +
            `">${cell}</div>`,
        )
        .join(""),
    ),
    "</div>",
  ].join("");

  // The export page rewrites v1 `<table>` markup before rendering, so run the
  // same normalizer here to measure what the app actually exports.
  const slides = [
    normalize(htmlTable),
    canvasChart,
    photos,
    `${svgDiagram}${scaledCard}`,
    gridTable,
  ];
  const titles = ["HTML table", "Canvas chart", "Photos", "SVG diagram + scaled card", "CSS grid table"];
  const slideMarkup = slides
    .map(
      (inner, index) =>
        `<div class="main-slide"><div class="slide-export-inner">` +
        `${heading(`${index + 1} - ${titles[index]}`)}${inner}</div></div>`,
    )
    .join("\n");

  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Export fidelity fixture</title>
<style>
  html, body { margin: 0; padding: 0; background: #ffffff; }
  #presentation-slides-wrapper {
    display: flex; flex-direction: column; align-items: flex-start;
    gap: 0; margin: 0; padding: 0;
  }
  #presentation-slides-wrapper .main-slide {
    width: 1280px; min-width: 1280px; max-width: 1280px;
    height: 720px; min-height: 720px; max-height: 720px;
    flex: 0 0 720px; margin: 0; padding: 0;
    overflow: hidden; background: #ffffff; position: relative;
  }
  #presentation-slides-wrapper .slide-export-inner {
    position: relative; width: 1280px; height: 720px; overflow: hidden;
  }
</style>
</head>
<body>
<div id="presentation-slides-wrapper">
${slideMarkup}
</div>
<script>
(function () {
  var canvas = document.getElementById("fidelity-chart");
  var context = canvas.getContext("2d");
  var values = [38, 52, 61, 74, 89];
  var labels = ["2019", "2020", "2021", "2022", "2023"];
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, 560, 320);
  context.strokeStyle = "#e2e8f0";
  context.lineWidth = 1;
  for (var line = 0; line <= 4; line += 1) {
    var y = 40 + line * 60;
    context.beginPath();
    context.moveTo(60, y);
    context.lineTo(540, y);
    context.stroke();
  }
  context.font = "14px Arial";
  context.textAlign = "center";
  for (var index = 0; index < values.length; index += 1) {
    var barHeight = values[index] * 2.4;
    var x = 84 + index * 92;
    context.fillStyle = "#2563eb";
    context.fillRect(x, 280 - barHeight, 56, barHeight);
    context.fillStyle = "#0f172a";
    context.fillText(labels[index], x + 28, 302);
    context.fillText(String(values[index]), x + 28, 280 - barHeight - 8);
  }
})();
</script>
</body>
</html>
`;
}

function sha256(buffer) {
  return createHash("sha256").update(buffer).digest("hex");
}

function startFixtureServer(html, photo) {
  const server = createServer((request, response) => {
    const pathname = new URL(request.url ?? "/", "http://127.0.0.1").pathname;
    if (pathname === "/" || pathname === "/fixture.html") {
      response.writeHead(200, {
        "content-type": "text/html; charset=utf-8",
        "cache-control": "no-store",
      });
      response.end(html);
      return;
    }
    if (pathname === "/assets/photo.png") {
      response.writeHead(200, {
        "content-type": "image/png",
        "content-length": photo.length,
        "cache-control": "no-store",
      });
      response.end(photo);
      return;
    }
    response.writeHead(404, { "content-type": "text/plain" }).end("not found");
  });

  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      resolve({ server, port: typeof address === "object" && address ? address.port : 0 });
    });
  });
}

function runExportRunner(taskPath, env) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [runnerPath, taskPath], {
      cwd: exportDirectory,
      env,
      stdio: ["ignore", "pipe", "pipe"],
    });
    const timer = setTimeout(() => {
      child.kill();
      reject(new Error(`Export runner timed out after ${EXPORT_TIMEOUT_MS}ms`));
    }, EXPORT_TIMEOUT_MS);
    child.stdout.on("data", (chunk) => process.stderr.write(chunk));
    child.stderr.on("data", (chunk) => process.stderr.write(chunk));
    child.once("error", (error) => {
      clearTimeout(timer);
      reject(error);
    });
    child.once("close", (code) => {
      clearTimeout(timer);
      if (code === 0) resolve();
      else reject(new Error(`Export runner exited with code ${code}`));
    });
  });
}

function pngSize(buffer) {
  if (buffer.length < 24 || buffer.readUInt32BE(0) !== 0x89504e47) return null;
  return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) };
}

function jpegSize(buffer) {
  if (buffer.length < 4 || buffer[0] !== 0xff || buffer[1] !== 0xd8) return null;
  let offset = 2;
  while (offset + 9 < buffer.length) {
    if (buffer[offset] !== 0xff) {
      offset += 1;
      continue;
    }
    const marker = buffer[offset + 1];
    if (marker === 0xd8 || marker === 0x01 || (marker >= 0xd0 && marker <= 0xd7)) {
      offset += 2;
      continue;
    }
    if (marker === 0xd9 || marker === 0xda) break;
    if (marker >= 0xc0 && marker <= 0xcf && marker !== 0xc4 && marker !== 0xc8 && marker !== 0xcc) {
      return { height: buffer.readUInt16BE(offset + 5), width: buffer.readUInt16BE(offset + 7) };
    }
    offset += 2 + buffer.readUInt16BE(offset + 2);
  }
  return null;
}

function gifSize(buffer) {
  if (buffer.length < 10 || buffer.toString("ascii", 0, 3) !== "GIF") return null;
  return { width: buffer.readUInt16LE(6), height: buffer.readUInt16LE(8) };
}

function svgSize(buffer) {
  const text = buffer.toString("utf8");
  const width = /\bwidth="([\d.]+)/i.exec(text);
  const height = /\bheight="([\d.]+)/i.exec(text);
  return width && height ? { width: Number(width[1]), height: Number(height[1]) } : null;
}

function mediaDimensions(buffer, filename) {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".png")) return pngSize(buffer);
  if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return jpegSize(buffer);
  if (lower.endsWith(".gif")) return gifSize(buffer);
  if (lower.endsWith(".svg")) return svgSize(buffer);
  return null;
}

function readExtent(block) {
  const cx = /<a:ext\b[^>]*\bcx="(\d+)"/.exec(block)?.[1];
  const cy = /<a:ext\b[^>]*\bcy="(\d+)"/.exec(block)?.[1];
  if (!cx || !cy) return null;
  return { width: Number(cx) / EMU_PER_INCH, height: Number(cy) / EMU_PER_INCH };
}

async function analyzePptx(pptxPath, { photoSha256 }) {
  const JSZip = loadExportCoreDependency("jszip");
  const zip = await JSZip.loadAsync(await fs.readFile(pptxPath));
  const presentationXml = (await zip.file("ppt/presentation.xml")?.async("string")) ?? "";
  const slideSizeMatch = /<p:sldSz\b[^>]*\bcx="(\d+)"[^>]*\bcy="(\d+)"/.exec(presentationXml);

  const slideNames = Object.keys(zip.files)
    .filter((name) => /^ppt\/slides\/slide\d+\.xml$/.test(name))
    .sort((left, right) => {
      const leftNumber = Number(/(\d+)\.xml$/.exec(left)?.[1] ?? 0);
      const rightNumber = Number(/(\d+)\.xml$/.exec(right)?.[1] ?? 0);
      return leftNumber - rightNumber;
    });

  const mediaCache = new Map();
  const readMedia = async (mediaPath) => {
    if (mediaCache.has(mediaPath)) return mediaCache.get(mediaPath);
    const file = zip.file(mediaPath);
    if (!file) return null;
    const bytes = await file.async("nodebuffer");
    const info = {
      path: mediaPath,
      name: path.posix.basename(mediaPath),
      bytes: bytes.length,
      dimensions: mediaDimensions(bytes, mediaPath),
      sha256: sha256(bytes),
      originalPhoto: sha256(bytes) === photoSha256,
    };
    mediaCache.set(mediaPath, info);
    return info;
  };

  const rows = [];
  const summaries = [];

  for (const slideName of slideNames) {
    const slide = Number(/(\d+)\.xml$/.exec(slideName)?.[1] ?? 0);
    const xml = (await zip.file(slideName)?.async("string")) ?? "";
    const relsPath = `ppt/slides/_rels/${path.posix.basename(slideName)}.rels`;
    const relsXml = (await zip.file(relsPath)?.async("string")) ?? "";
    const rels = new Map();
    for (const tag of relsXml.match(/<Relationship\b[^>]*>/g) ?? []) {
      const id = /\bId="([^"]+)"/.exec(tag)?.[1];
      const target = /\bTarget="([^"]+)"/.exec(tag)?.[1];
      if (id && target) rels.set(id, path.posix.normalize(path.posix.join("ppt/slides", target)));
    }

    const summary = { slide, pictures: 0, tables: 0, charts: 0, shapes: 0, textShapes: 0 };

    for (const match of xml.matchAll(/<p:pic>([\s\S]*?)<\/p:pic>/g)) {
      const block = match[1];
      const element = /<p:cNvPr\b[^>]*\bname="([^"]*)"/.exec(block)?.[1] ?? "(unnamed)";
      const embed = /\br:embed="([^"]+)"/.exec(block)?.[1];
      const mediaPath = embed ? rels.get(embed) : undefined;
      const media = mediaPath ? await readMedia(mediaPath) : null;
      const extent = readExtent(block);
      const isVector = Boolean(media?.path.toLowerCase().endsWith(".svg"));
      const dpi =
        !isVector && media?.dimensions && extent && extent.width > 0 && extent.height > 0
          ? media.dimensions.width / extent.width
          : null;
      summary.pictures += 1;
      rows.push({
        slide,
        element,
        kind: isVector ? "vector svg" : "picture",
        frameIn: extent ? `${extent.width.toFixed(2)}x${extent.height.toFixed(2)}` : "-",
        media: media?.name ?? "(missing)",
        pixels: media?.dimensions
          ? `${isVector ? "svg " : ""}${media.dimensions.width}x${media.dimensions.height}`
          : "-",
        dpi: dpi ? dpi.toFixed(0) : "-",
        notes: isVector
          ? "svgBlip (scalable vector)"
          : media?.originalPhoto
            ? "original photo bytes"
            : "",
      });
    }

    for (const block of xml.match(/<p:graphicFrame>[\s\S]*?<\/p:graphicFrame>/g) ?? []) {
      const element = /<p:cNvPr\b[^>]*\bname="([^"]*)"/.exec(block)?.[1] ?? "(unnamed)";
      const extent = readExtent(block);
      const frameIn = extent ? `${extent.width.toFixed(2)}x${extent.height.toFixed(2)}` : "-";
      if (block.includes("<a:tbl>")) {
        const rowsCount = (block.match(/<a:tr\b/g) ?? []).length;
        const cells = (block.match(/<a:tc\b/g) ?? []).length;
        summary.tables += 1;
        rows.push({
          slide,
          element,
          kind: "native table",
          frameIn,
          media: "-",
          pixels: "-",
          dpi: "-",
          notes: `${rowsCount} rows / ${cells} cells`,
        });
      } else if (/chart/i.test(block)) {
        summary.charts += 1;
        rows.push({
          slide,
          element,
          kind: "native chart",
          frameIn,
          media: "-",
          pixels: "-",
          dpi: "-",
          notes: "",
        });
      }
    }

    for (const block of xml.match(/<p:sp>[\s\S]*?<\/p:sp>/g) ?? []) {
      summary.shapes += 1;
      if (block.includes("<a:t>")) summary.textShapes += 1;
    }
    summaries.push(summary);
  }

  return {
    slideSize: slideSizeMatch
      ? {
          widthIn: Number(slideSizeMatch[1]) / EMU_PER_INCH,
          heightIn: Number(slideSizeMatch[2]) / EMU_PER_INCH,
        }
      : null,
    rows,
    summaries,
    media: [...mediaCache.values()],
  };
}

function printReport(report, context) {
  const lines = [];
  lines.push("Export fidelity report");
  lines.push("======================");
  lines.push(`pptx:         ${context.pptxPath}`);
  lines.push(`fixture:      ${context.fixtureUrl}`);
  lines.push(`source photo: ${PHOTO_SIZE.width}x${PHOTO_SIZE.height} sha256=${context.photoSha256.slice(0, 16)}`);
  if (report.slideSize) {
    lines.push(
      `slide size:   ${report.slideSize.widthIn.toFixed(3)} x ${report.slideSize.heightIn.toFixed(3)} in`,
    );
  }
  lines.push("");

  const columns = [
    { key: "slide", title: "Slide", width: 5 },
    { key: "element", title: "Element", width: 30 },
    { key: "kind", title: "Kind", width: 12 },
    { key: "frameIn", title: "Frame (in)", width: 14 },
    { key: "media", title: "Media", width: 24 },
    { key: "pixels", title: "Pixels", width: 11 },
    { key: "dpi", title: "DPI", width: 6 },
    { key: "notes", title: "Notes", width: 0 },
  ];
  const formatRow = (row) =>
    columns
      .map((column) => {
        const value = String(row[column.key] ?? "");
        return column.width ? value.slice(0, column.width).padEnd(column.width) : value;
      })
      .join("  ")
      .trimEnd();

  lines.push(formatRow(Object.fromEntries(columns.map((column) => [column.key, column.title]))));
  lines.push(
    formatRow(
      Object.fromEntries(columns.map((column) => [column.key, "-".repeat(column.width || 16)])),
    ),
  );
  for (const row of report.rows) lines.push(formatRow(row));
  lines.push("");

  lines.push("Slide summaries");
  lines.push("---------------");
  for (const summary of report.summaries) {
    lines.push(
      `slide ${summary.slide}: pictures=${summary.pictures} tables=${summary.tables} ` +
        `charts=${summary.charts} shapes=${summary.shapes} textShapes=${summary.textShapes}`,
    );
  }
  lines.push("");

  const pictures = report.rows.filter((row) => row.kind === "picture");
  const dpis = pictures.map((row) => Number(row.dpi)).filter((value) => Number.isFinite(value));
  const originalPhotos = pictures.filter((row) => row.notes.includes("original photo bytes"));
  const nativeTables = report.rows.filter((row) => row.kind === "native table").length;
  const nativeCharts = report.rows.filter((row) => row.kind === "native chart").length;

  lines.push("Findings");
  lines.push("--------");
  lines.push(`native tables (a:tbl):   ${nativeTables}`);
  lines.push(`native charts:           ${nativeCharts}`);
  lines.push(`pictures (p:pic):        ${pictures.length}`);
  if (dpis.length > 0) {
    lines.push(
      `nominal picture DPI:     min ${Math.min(...dpis)} / max ${Math.max(...dpis)} ` +
        `(a 1280x720 CSS slide is 13.333x7.5 in, so 96 CSS px/in)`,
    );
  }
  lines.push(
    `original photo bytes:    ${originalPhotos.length > 0 ? `preserved in ${originalPhotos.length} picture(s)` : "not preserved"}`,
  );

  lines.push("");
  lines.push("Media files");
  lines.push("-----------");
  for (const media of report.media) {
    const dimensions = media.dimensions
      ? `${media.dimensions.width}x${media.dimensions.height}`
      : "vector";
    lines.push(
      `${media.name.padEnd(30)} ${dimensions.padEnd(11)} ${(media.bytes / 1024).toFixed(1).padStart(8)} KB  ` +
        `sha256=${media.sha256.slice(0, 16)}${media.originalPhoto ? "  (source photo)" : ""}`,
    );
  }

  lines.push("");
  lines.push("Fixture elements");
  lines.push("----------------");
  lines.push("slide 1  <table>      1120 CSS px wide, 4 columns x 6 rows (normalized like the export page)");
  lines.push("slide 2  <canvas>     backing store 1120x640 (2x CSS px), frame 560x320");
  lines.push("slide 3  <img> x2     480x320 frame, 2400x1600 source; left has border-radius, right is plain");
  lines.push("slide 4  <svg>+card   420x300 inline SVG with <text>; 520x320 gradient card scaled to 0.85");
  lines.push("slide 5  CSS grid     1120 CSS px wide, 4 columns x 5 rows (what template-v2 renderTable emits)");
  lines.push("");
  console.log(lines.join("\n"));
}

async function main() {
  const options = parseArguments(process.argv.slice(2));
  if (!existsSync(runnerPath)) {
    throw new Error(`Missing ${runnerPath}. Run "npm run sync:presentation-export" first.`);
  }

  const sharp = loadExportCoreDependency("sharp");
  const outDirectory = options.outDirectory;
  const tempDirectory = path.join(outDirectory, "tmp");
  await fs.mkdir(tempDirectory, { recursive: true });

  const photo = await createSourcePhoto(sharp);
  const photoSha256 = sha256(photo);
  const normalize = await loadSmartSlideNormalizer();
  const html = renderFixtureHtml({ photoUrl: "/assets/photo.png", normalize });
  const { server, port } = await startFixtureServer(html, photo);
  const fixtureUrl = `http://127.0.0.1:${port}/fixture.html`;

  const taskPath = path.join(outDirectory, "task.json");
  const responsePath = taskPath.replace(/\.json$/i, ".response.json");
  await fs.rm(responsePath, { force: true });
  await fs.writeFile(
    taskPath,
    JSON.stringify({ type: "export", url: fixtureUrl, format: "pptx", title: "export-fidelity-report" }),
    "utf8",
  );

  const chromePath = options.chromePath ?? findBrowser();
  const env = { ...process.env, APP_DATA_DIRECTORY: outDirectory, TEMP_DIRECTORY: tempDirectory };
  if (chromePath) env.PUPPETEER_EXECUTABLE_PATH = chromePath;
  else delete env.PUPPETEER_EXECUTABLE_PATH;

  console.error(`[fidelity] browser: ${chromePath ?? "(export-core managed download)"}`);
  console.error(`[fidelity] exporting ${fixtureUrl}`);
  try {
    await runExportRunner(taskPath, env);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }

  const response = JSON.parse(await fs.readFile(responsePath, "utf8"));
  const pptxPath = response.path ?? response.file_path;
  if (!pptxPath) {
    throw new Error(`Export response did not include a file path: ${JSON.stringify(response)}`);
  }

  const report = await analyzePptx(pptxPath, { photoSha256 });
  printReport(report, { pptxPath, fixtureUrl, photoSha256 });
  await fs.writeFile(
    path.join(outDirectory, "report.json"),
    JSON.stringify({ pptxPath, fixtureUrl, photoSha256, ...report }, null, 2),
    "utf8",
  );
  await fs.writeFile(path.join(outDirectory, "fixture.html"), html, "utf8");
  console.log(`[fidelity] pptx:   ${pptxPath}`);
  console.log(`[fidelity] report: ${path.join(outDirectory, "report.json")}`);
}

main().catch((error) => {
  console.error("[fidelity]", error);
  process.exitCode = 1;
});
