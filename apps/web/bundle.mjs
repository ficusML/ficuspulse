import { build } from "esbuild";
await build({
  entryPoints: ["../../packages/rum/index.js"],
  nodePaths: ["./node_modules"],
  bundle: true,
  minify: true,
  outfile: "public/rum.js",
});
