/* Positive integer femtoseconds. This function receives only revealed costs. */
function inspectCosts(left, observed, order, radius=25000) {
  if(!Number.isSafeInteger(radius)||radius<0||radius>100000) throw new Error('Invalid sensitivity radius.');
  const needed=2*radius;
  const valid = x => Number.isSafeInteger(x) && x > 0;
  const ids = left.map((_,i) => i);
  if(left.length !== 6 || !left.every(valid) || order.length !== 6 ||
     !ids.every(i => order.includes(i)) || !(observed instanceof Map) ||
     Array.from(observed).some(([i,x]) => !ids.includes(i) || !valid(x))) {
    throw new Error("Expected six positive times and a valid observation set.");
  }
  const open = ids.filter(i => !observed.has(i));
  const cost = ids.map(i => observed.has(i) ? Math.max(left[i], observed.get(i)) : null);
  const upper = observed.size ? Math.min(...cost.filter(valid)) : null;
  const leader = upper === null ? null : cost.indexOf(upper);
  const floors = cost.map((v,i) => v ?? left[i]);
  const lower = Math.min(...floors);
  const gap = leader === null ? null : Math.min(...floors.filter((_,i) => i !== leader)) - upper;
  const certified = upper !== null && upper === lower;
  const strict = gap !== null && gap > needed;
  const active = order.filter(i => open.includes(i) && (upper === null || left[i] < upper));
  const next = active[0] ?? null;
  const possibleStrict = !strict && (leader === null || cost.every((v,i) =>
    v === null || i === leader || v > upper + needed) || !certified);
  const unresolved = upper === null ? [] : open.filter(i => left[i] <= upper + needed);
  const marginNext=certified&&possibleStrict ? order.find(i=>unresolved.includes(i))??null:null;
  return {marginNext,cost,upper,leader,lower,gap,certified,strict,next,active,possibleStrict,unresolved};
}
if(typeof module !== 'undefined') module.exports=inspectCosts;
