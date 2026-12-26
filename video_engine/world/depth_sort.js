/* v যত বেশি (সামনে) তত ওপরে; bias: একই গভীরতায় কে ওপরে */
((root) => {
  const V = root.V22 = root.V22 || {};
  V.depth = (v, bias = 0) => Math.round(v * 100000) + bias;
})(typeof window !== "undefined" ? window : globalThis);
