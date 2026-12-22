import {
  appendErrors,
  get,
  set
} from "./chunk-FK4R62NT.js";
import "./chunk-2CLD7BNN.js";
import "./chunk-WOOG5QLI.js";

// node_modules/@hookform/resolvers/dist/resolvers.mjs
var s = (r, s3, t3) => {
  if (r && "reportValidity" in r) {
    var o3;
    const n2 = null != (o3 = get(t3, s3)) ? o3 : t3[s3.replace(/\.(\d+)(?=\.|$)/g, "[$1]")];
    r.setCustomValidity(n2 && n2.message || ""), r.reportValidity();
  }
};
var t = (r, t3) => {
  (t3.names || Object.keys(t3.fields)).forEach((o3) => {
    const n2 = t3.names ? get(t3.fields, o3) : t3.fields[o3];
    n2 && n2.ref && "reportValidity" in n2.ref ? s(n2.ref, o3, r) : n2 && n2.refs && n2.refs.forEach((e) => s(e, o3, r));
  });
};
var o = (s3, o3) => {
  o3.shouldUseNativeValidation && t(s3, o3);
  const f = {}, c = n(o3.names || Object.keys(s3));
  for (const t3 in s3) {
    const n2 = get(o3.fields, t3), a = Object.assign(s3[t3] || {}, { ref: n2 && n2.refs ? n2.refs[0] : n2 && n2.ref });
    if (c.has(i(t3))) {
      const s4 = Object.assign({}, get(f, t3));
      set(s4, "root", a), set(f, t3, s4);
    } else set(f, t3, a);
  }
  return f;
};
var n = (e) => {
  const r = /* @__PURE__ */ new Set();
  for (const s3 of e) {
    const e2 = i(s3);
    for (let s4 = e2.indexOf("."); -1 !== s4; s4 = e2.indexOf(".", s4 + 1)) {
      const t3 = e2.charCodeAt(s4 + 1);
      t3 >= 48 && t3 <= 57 && r.add(e2.slice(0, s4));
    }
  }
  return r;
};
function i(e) {
  return e.replace(/\[(\d+)]/g, ".$1").replace(/[[\]]/g, "");
}

// node_modules/@hookform/resolvers/zod/dist/zod.mjs
function o2() {
  return o2 = Object.assign ? Object.assign.bind() : function(r) {
    for (var e = 1; e < arguments.length; e++) {
      var n2 = arguments[e];
      for (var o3 in n2) ({}).hasOwnProperty.call(n2, o3) && (r[o3] = n2[o3]);
    }
    return r;
  }, o2.apply(null, arguments);
}
function t2(r, e) {
  try {
    var n2 = r();
  } catch (r2) {
    return e(r2);
  }
  return n2 && n2.then ? n2.then(void 0, e) : n2;
}
function s2(r, e) {
  for (var o3 = /* @__PURE__ */ Object.create(null), t3 = r.slice(), s3 = 0; s3 < t3.length; s3++) {
    var i3 = t3[s3], u2 = i3.code, a = i3.message, c = i3.path.join(".");
    if (!o3[c]) if ("unionErrors" in i3) {
      var l, f, d = i3.unionErrors.reduce(function(r2, e2) {
        return e2.errors.length < r2.errors.length ? e2 : r2;
      }).errors[0];
      o3[c] = { message: null != (l = null == d ? void 0 : d.message) ? l : a, type: null != (f = null == d ? void 0 : d.code) ? f : u2 };
    } else o3[c] = { message: a, type: u2 };
    if ("unionErrors" in i3 && i3.unionErrors.forEach(function(r2) {
      return r2.errors.forEach(function(r3) {
        return t3.push(r3);
      });
    }), e) {
      var h = o3[c].types, v = h && h[i3.code];
      o3[c] = appendErrors(c, e, o3, u2, v ? [].concat(v, i3.message) : i3.message);
    }
  }
  return o3;
}
function i2(r, e) {
  for (var t3 = /* @__PURE__ */ Object.create(null), s3 = r.slice(), i3 = function() {
    var r2 = s3[u2], i4 = r2.code, a = r2.message, c = r2.path.join(".");
    if (!t3[c]) if ("invalid_union" === r2.code && r2.errors.length > 0) {
      var l, f, d = r2.errors.reduce(function(r3, e2) {
        return e2.length < r3.length ? e2 : r3;
      })[0];
      t3[c] = { message: null != (l = null == d ? void 0 : d.message) ? l : a, type: null != (f = null == d ? void 0 : d.code) ? f : i4 };
    } else t3[c] = { message: a, type: i4 };
    if ("invalid_union" === r2.code && r2.errors.forEach(function(e2) {
      return e2.forEach(function(e3) {
        return s3.push(o2({}, e3, { path: [].concat(r2.path, e3.path) }));
      });
    }), e) {
      var h = t3[c].types, v = h && h[r2.code];
      t3[c] = appendErrors(c, e, t3, i4, v ? [].concat(v, r2.message) : r2.message);
    }
  }, u2 = 0; u2 < s3.length; u2++) i3();
  return t3;
}
function u(n2, o3, u2) {
  if (void 0 === u2 && (u2 = {}), (function(r) {
    return "_zod" in r && "object" == typeof r._zod;
  })(n2)) return function(s3, a, c) {
    try {
      return Promise.resolve(t2(function() {
        function e(e2) {
          return c.shouldUseNativeValidation && t({}, c), { errors: {}, values: u2.raw ? Object.assign({}, s3) : e2 };
        }
        var t3 = n2;
        return "sync" === u2.mode ? e(t3.parse(s3, o3)) : Promise.resolve(t3.parseAsync(s3, o3)).then(e);
      }, function(r) {
        if ((function(r2) {
          var e;
          return !(null == r2 || null == (e = r2._zod) || null == (e = e.traits) || !e.has("$ZodError"));
        })(r)) return { values: {}, errors: o(i2(r.issues, !c.shouldUseNativeValidation && "all" === c.criteriaMode), c) };
        throw r;
      }));
    } catch (r) {
      return Promise.reject(r);
    }
  };
  if ((function(r) {
    return "_def" in r && "object" == typeof r._def;
  })(n2)) return function(i3, a, c) {
    try {
      return Promise.resolve(t2(function() {
        return Promise.resolve(n2["sync" === u2.mode ? "parse" : "parseAsync"](i3, o3)).then(function(e) {
          return c.shouldUseNativeValidation && t({}, c), { errors: {}, values: u2.raw ? Object.assign({}, i3) : e };
        });
      }, function(r) {
        if ((function(r2) {
          return Array.isArray(null == r2 ? void 0 : r2.issues);
        })(r)) return { values: {}, errors: o(s2(r.errors, !c.shouldUseNativeValidation && "all" === c.criteriaMode), c) };
        throw r;
      }));
    } catch (r) {
      return Promise.reject(r);
    }
  };
  throw new Error("Invalid input: not a Zod schema");
}
export {
  u as zodResolver
};
//# sourceMappingURL=@hookform_resolvers_zod.js.map
