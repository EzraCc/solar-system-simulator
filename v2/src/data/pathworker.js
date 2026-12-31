// The worker that works out the paths of spacecraft, one stretch at a time, so
// the page keeps answering taps meanwhile. pathsolver.js starts it and asks.
//
//   in:  {base, indexFile}            once: the page's own data (loader.dataSource)
//        {id, key, depart, arrive}    a coast of flight `key`, by its leg's dates
//   out: {id, solved} | {id, error}   what engine solveCoast returns
//
// It reads the flight's path file itself (the browser has it: the page just
// did) with the same loader and engine, so the numbers are the page's own.
import * as loader from './loader.js';
import { getRaw, isNbodyLeg, coastForces, solveCoast } from '../../../engine/index.js';

self.onmessage = async ({ data }) => {
  if (data.base) { loader.init(data.base, { indexFile: data.indexFile }).catch(() => {}); return; }
  const { id, key, depart, arrive } = data;
  try {
    await loader.init(); // the one above, or its error
    await loader.loadPath(key);
    const raw = getRaw(key);
    const leg = raw.legs.find((l) => isNbodyLeg(l) && l.departDate === depart && l.arrivalDate === arrive);
    if (!leg) throw new Error(`no coast ${depart} to ${arrive}`);
    self.postMessage({ id, solved: solveCoast(leg, coastForces(raw, leg)) });
  } catch (err) {
    self.postMessage({ id, error: `${key}: ${(err && err.message) || err}` });
  }
};
