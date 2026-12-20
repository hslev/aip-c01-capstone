// Stand-in config that matches no file, reproducing the silent zero-modules
// cruise (the real-world cause is a missing or unsupported TypeScript compiler).
module.exports = {
  forbidden: [],
  options: { includeOnly: "^no-such-folder/" },
};
