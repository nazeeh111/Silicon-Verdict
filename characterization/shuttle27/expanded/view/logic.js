// The same functions run in the offline viewer and its exhaustive Node checks.
"use strict";
const ShuttleGrid = (() => {
  const sizes = {
    2: {
      shape: [1, 1],
      label: "Two single tiles",
      intent: "Compare one pair of adders in both orders.",
    },
    4: {
      shape: [1, 2],
      label: "Two strips",
      intent: "Rank four methods in both orders. One copy of each per block.",
    },
    6: {
      label: "Six single tiles",
      intent:
        "Compare every pair among Direct, Neural and Skip 8 in both orders.",
    },
    8: {
      shape: [2, 2],
      label: "Two squares",
      intent:
        "Compare all four methods with two copies of each in every block.",
    },
    14: {
      label: "Six singles and two squares",
      intent:
        "Compare three methods across both block sizes. Keep Stagger on the squares.",
    },
  };
  function grid(record, omit = -1) {
    const h = record.rows.length,
      w = record.rows[0].length;
    const free = [],
      cells = [];
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const r = y < h / 2 ? h / 2 - 1 - y : y - h / 2,
          c = x < w / 2 ? w / 2 - 1 - x : x - w / 2;
        const mux =
          4 * Math.floor(r / 2) + 2 * Number(x >= w / 2) + Number(y >= h / 2);
        const block = 2 * c + (r % 2);
        const live = !record.inactive.includes(mux);
        const addr = live ? 32 * mux + block : null;
        const state = record.rows[y][x];
        const removed = live && addr === omit && state === "F";
        const p = {
          x,
          y,
          branch: mux,
          block,
          addr,
          index: y * w + x,
          free: live && state === "F" && !removed,
          state,
          removed,
        };
        cells.push(p);
        if (p.free) free.push(p);
      }
    }
    free.sort((a, b) => a.addr - b.addr);
    return { cells, free, w, h, omit };
  }
  function shapes(g, [dx, dy]) {
    let arms = [];
    for (const p of g.free) {
      const members = [];
      for (let j = 0; j < dy; j++)
        for (let i = 0; i < dx; i++) {
          const y = p.y + (p.y % 2 ? j : -j),
            x = p.x + (p.x >= g.w / 2 ? -i : i);
          const k = g.w * y + x;
          if (
            x >= 0 &&
            x < g.w &&
            y >= 0 &&
            y < g.h &&
            x >= g.w / 2 === p.x >= g.w / 2 &&
            g.cells[k].free
          )
            members.push(k);
        }
      if (members.length !== dx * dy) continue;
      members.sort((a, b) => a - b);
      arms.push({ ...p, members, key: members.join(".") });
    }
    return arms;
  }
  const overlap = (a, b) => a.members.some((k) => b.members.includes(k));
  function reflected(g, arms) {
    const lookup = new Map(arms.map((p) => [p.index, p]));
    const pairs = [];
    for (const left of arms) {
      if (left.x >= g.w / 2) continue;
      const right = lookup.get(left.y * g.w + g.w - left.x - 1);
      if (
        right &&
        left.block === right.block &&
        left.branch !== right.branch &&
        !overlap(left, right)
      )
        pairs.push([left, right]);
    }
    return pairs;
  }
  function pairList(g, arms, mirror) {
    const unique = new Map();
    function remember(a, b) {
      const key = a.key < b.key ? a.key + "/" + b.key : b.key + "/" + a.key;
      if (!unique.has(key)) unique.set(key, [a, b]);
    }
    if (mirror) for (const pair of reflected(g, arms)) remember(...pair);
    else
      for (let i = 0; i < arms.length; i++)
        for (let j = i + 1; j < arms.length; j++) {
          const a = arms[i],
            b = arms[j];
          if (a.branch !== b.branch && !overlap(a, b)) remember(a, b);
        }
    return [...unique.values()];
  }
  function plan(g, tiles, mirror = true) {
    if (!sizes[tiles]) throw new RangeError("unknown experiment");
    const simple = sizes[tiles].shape;
    if (simple) {
      const list = pairList(g, shapes(g, simple), mirror);
      return {
        count: list.length,
        unit: "footprint pairs",
        at(index) {
          if (!Number.isInteger(index) || index < 0 || index >= list.length)
            throw new RangeError("option");
          return [list[index]];
        },
      };
    }
    const slots = reflected(g, shapes(g, [1, 1]));
    const squares = tiles === 6 ? [null] : reflected(g, shapes(g, [2, 2]));
    let count = 0;
    const spans = [];
    for (const square of squares) {
      const groups = new Map();
      for (const pair of slots) {
        if (
          square &&
          pair.some((p) =>
            square.some((q) => p.branch === q.branch || overlap(p, q)),
          )
        )
          continue;
        if (!groups.has(pair[0].branch)) groups.set(pair[0].branch, []);
        groups.get(pair[0].branch).push(pair);
      }
      const arr = [...groups.values()];
      for (let i = 0; i < arr.length; i++)
        for (let j = i + 1; j < arr.length; j++)
          for (let k = j + 1; k < arr.length; k++) {
            const nx = arr[i].length,
              ny = arr[j].length,
              nz = arr[k].length;
            spans.push({
              start: count,
              size: nx * ny * nz,
              x: arr[i],
              y: arr[j],
              z: arr[k],
              square,
            });
            count += nx * ny * nz;
          }
    }
    return {
      count,
      unit: "address sets",
      at(index) {
        if (!Number.isInteger(index) || index < 0 || index >= count)
          throw new RangeError("option");
        let l = 0,
          h = spans.length;
        while (l + 1 < h) {
          const mid = (l + h) >> 1;
          if (spans[mid].start <= index) l = mid;
          else h = mid;
        }
        const { x, y, z, start, square } = spans[l];
        let offset = index - start;
        let c = z[offset % z.length];
        offset = Math.floor(offset / z.length);
        let b = y[offset % y.length];
        offset = Math.floor(offset / y.length);
        const out = [x[offset], b, c];
        if (square) out.push(square);
        return out;
      },
      spans,
    };
  }
  function addresses(pairs) {
    return pairs.flat().map((p) => p.addr);
  }
  function selected(pairs) {
    const marked = new Map();
    for (let j = 0; j < pairs.length; j++)
      for (let i = 0; i < 2; i++) {
        const block = pairs[j][i];
        for (const tile of block.members) {
          if (marked.has(tile)) throw new Error("overlapping blocks");
          marked.set(tile, {
            group: j + 1,
            side: i,
            anchor: tile === block.index,
            addr: block.addr,
          });
        }
      }
    return marked;
  }
  return { sizes, grid, shapes, reflected, plan, selected, addresses };
})();
if (typeof module !== "undefined") module.exports = ShuttleGrid;
