import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

function vendorChunk(id: string) {
  if (!id.includes("node_modules")) {
    return undefined;
  }

  if (/[\\/]node_modules[\\/](react|react-dom|scheduler)[\\/]/.test(id)) {
    return "vendor-react";
  }
  if (/[\\/]node_modules[\\/]@tanstack[\\/]react-query[\\/]/.test(id)) {
    return "vendor-query";
  }
  if (/[\\/]node_modules[\\/](@tabler[\\/]icons-react|lucide-react)[\\/]/.test(id)) {
    return "vendor-icons";
  }
  if (/[\\/]node_modules[\\/]framer-motion[\\/]/.test(id)) {
    return "vendor-motion";
  }

  if (/[\\/]node_modules[\\/]cytoscape[\\/]/.test(id)) {
    return "mermaid-cytoscape";
  }
  if (/[\\/]node_modules[\\/](cytoscape-cose-bilkent|cytoscape-fcose)[\\/]/.test(id)) {
    return "mermaid-cytoscape-layouts";
  }
  if (/[\\/]node_modules[\\/]katex[\\/]/.test(id)) {
    return "mermaid-katex";
  }
  if (/[\\/]node_modules[\\/](d3|d3-[^\\/]+|dagre-d3-es)[\\/]/.test(id)) {
    return "mermaid-d3";
  }

  return undefined;
}

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: vendorChunk,
      },
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/health": "http://127.0.0.1:8000",
      "/search": "http://127.0.0.1:8000",
      "/documents": "http://127.0.0.1:8000",
      "/reviews": "http://127.0.0.1:8000",
    },
  },
});
