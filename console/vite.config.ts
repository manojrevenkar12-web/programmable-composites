import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The console reads the lab's generated data from /data (public/data). base "./" lets the build be
// opened from any path, including GitHub Pages.
export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
});
