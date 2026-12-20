import next from "eslint-config-next";

const config = [
  ...next,
  { ignores: [".next/**", "node_modules/**", "src/api/schema.d.ts", "public/sw.js"] },
];

export default config;
