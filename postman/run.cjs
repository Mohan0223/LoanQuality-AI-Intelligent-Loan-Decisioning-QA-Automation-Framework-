'use strict';
const fs = require('node:fs');
const path = require('node:path');
const newman = require('newman');
const {sanitize,junit,html} = require('./report.cjs');

let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => input += chunk);
process.stdin.on('end', () => {
  let privateRun;
  try { privateRun = JSON.parse(input); } catch { console.error('Invalid private run input'); process.exitCode=2; return; }
  if (privateRun.values?.base_url !== 'http://127.0.0.1:8001') { console.error('Refused target'); process.exitCode=2; return; }
  const collection = JSON.parse(fs.readFileSync(path.join(__dirname,'phase11.collection.json'),'utf8'));
  if (privateRun.probe) collection.item[0].item[0].event[0].script.exec.unshift('pm.test("INTENTIONAL_NEWMAN_PROBE", () => pm.expect(pm.response.code).to.eql(500));');
  const label = privateRun.probe ? 'phase11-newman-probe' : 'phase11-newman';
  const output = path.resolve(__dirname,'../qa/reports');
  fs.mkdirSync(output,{recursive:true});
  newman.run({collection, environment:{values:Object.entries(privateRun.values).map(([key,value]) => ({key,value,enabled:true}))}, reporters:[],
    timeoutRequest:6000, timeoutScript:6000, insecure:false, iterationCount:1}, (error, summary) => {
      const report = sanitize(summary,Boolean(error));
      for (const [extension,value] of [['json',JSON.stringify(report,null,2)],['xml',junit(report)],['html',html(report)]]) { fs.writeFileSync(path.join(output,label+'.'+extension),value); if(!report.passed) fs.writeFileSync(path.join(output,label+'-failed-'+Date.now()+'.'+extension),value); }
      console.log(JSON.stringify({requests:report.requests,assertions:report.assertions,failures:report.failures,passed:report.passed}));
      process.exitCode=report.passed?0:1;
    });
});
