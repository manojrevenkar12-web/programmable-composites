// Screenshots of the built console for the README: npm run build && npm run screens
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join } from "node:path";
import { chromium } from "playwright";

const dist = new URL("../dist/", import.meta.url).pathname;
const out = new URL("../../docs/screens/", import.meta.url).pathname;
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".woff": "font/woff", ".svg": "image/svg+xml" };

const server = createServer(async (req, res) => {
  const asked = decodeURIComponent((req.url ?? "/").split("?")[0]);
  const path = asked === "/" ? "/index.html" : asked;
  try {
    const body = await readFile(join(dist, path));
    res.writeHead(200, { "content-type": types[extname(path)] ?? "application/octet-stream" });
    res.end(body);
  } catch {
    res.writeHead(404).end();
  }
}).listen(0);
const port = server.address().port;

// CHROME_PATH lets a machine with a different pre-installed Chromium run this without a download.
const browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {});
const page = await browser.newPage({ viewport: { width: 1440, height: 980 }, deviceScaleFactor: 2, reducedMotion: "reduce" });
for (const [name, hash, wait] of [
  ["design", "design", "Inverse design"],
  ["lab", "lab", "Lab assistant"],
  ["data", "data", "Test data"],
  ["evidence", "results", "Evidence"],
]) {{
  await page.goto(`http://localhost:${port}/#/${hash}`);
  await page.getByRole("heading", { level: 1, name: wait }).waitFor();
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${out}${name}.png`, fullPage: false });
  console.log(`docs/screens/${name}.png`);
}
await browser.close();
server.close();
