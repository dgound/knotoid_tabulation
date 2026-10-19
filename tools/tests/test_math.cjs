const assert = require('node:assert/strict');
const {toTex} = require('../../site/math.js');
assert.equal(toTex('A^(n)*m1'), 'A^{n} m_{1}');
assert.equal(toTex('A^(-n)*m_12'), 'A^{-n} m_{12}');
assert.equal(toTex('2*A^(n-1)+B^(-2)'), '2 A^{n-1}+B^{-2}');
assert.equal(toTex('p1^(2)+v^(3)+A^(-16)'), 'p_{1}^{2}+v^{3}+A^{-16}');
assert.equal(toTex('L1*w2*m1'), 'L_{1} w_{2} m_{1}');
assert.equal(toTex(null), null);
assert.equal(toTex('<img>'), null);
console.log('math conversion tests passed');

const fs=require('node:fs');const path=require('node:path');
const katex=require('../../site/vendor/katex/katex.min.js');
const site=path.resolve(__dirname,'../../site');
const manifest=JSON.parse(fs.readFileSync(path.join(site,'data/manifest.json')));
let count=0;
for(const descriptor of manifest.datasets){
 const payload=JSON.parse(fs.readFileSync(path.join(site,'data',descriptor.path)));
 for(const record of payload.records)for(const item of Object.values(record.invariants)){
  if(item.value==null)continue;
  const tex=item.tex||toTex(item.value);assert.ok(tex,record.id);
  katex.renderToString(tex,{throwOnError:true,trust:false});count++;
 }
}
console.log(`${count} catalogue formulas rendered successfully`);
