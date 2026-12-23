'use strict';
const escape = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));

function sanitize(summary, runtimeError = false) {
  const executions = summary?.run?.executions || [];
  const cases = executions.map(entry => ({
    name: String(entry.item?.name || 'Unnamed request'),
    path: entry.request?.url?.getPath?.() || "not available",
    status: Number(entry.response?.code || 0),
    milliseconds: Number(entry.response?.responseTime || 0),
    assertions: (entry.assertions || []).map(item => ({name: String(item.assertion), failed: Boolean(item.error || item.skipped)})),
    failed: Boolean(entry.requestError || !entry.response || !entry.assertions?.length || entry.assertions.some(item => item.error || item.skipped)),
  }));
  const runtimeFailures = (summary?.run?.failures || []).filter(item => item.error?.name !== 'AssertionError').map(item => ({kind: /^[A-Za-z]+Error$/.test(item.error?.name || '') ? item.error.name : 'RuntimeFailure', request: String(item.source?.name || 'Collection runtime')}));
  for (const failure of runtimeFailures) {
    const found = cases.find(item => item.name === failure.request);
    if (found) found.failed = true;
  }
  const globalFailure = runtimeError || Boolean(summary?.run?.failures?.length);
  if (globalFailure && !cases.some(item => item.failed)) {
    cases.push({name:'Collection runtime failure',status:0,milliseconds:0,assertions:[],failed:true});
  }
  const assertions = cases.reduce((sum, item) => sum + item.assertions.length, 0);
  return {tool:'Newman', runtimeFailures, secret_policy:'No payload, cookie, credential, response body or raw error export', cases, requests:executions.length, assertions,
    failures:cases.filter(item => item.failed).length, passed:!globalFailure && cases.length > 0 && assertions > 0 && cases.every(item => !item.failed)};
}

function junit(report) {
  return '<?xml version="1.0" encoding="UTF-8"?><testsuites><testsuite name="Phase11 Newman" tests="' + report.cases.length + '" failures="' + report.failures + '" errors="0" skipped="0">' +
    report.cases.map(item => '<testcase name="' + escape(item.name) + '" time="' + item.milliseconds/1000 + '">' + (item.failed ? '<failure message="Request/assertion/runtime failure; private details omitted"/>' : '') + '</testcase>').join('') + '</testsuite></testsuites>';
}

function html(report) {
  return '<!doctype html><html lang="en"><meta charset="utf-8"><title>Phase11 Newman</title><h1>Actual Newman execution</h1><p>Requests: '+report.requests+'; assertions: '+report.assertions+'; failing cases: '+report.failures+'</p><table><tr><th>Request</th><th>Status</th><th>Milliseconds</th><th>Result</th></tr>' + report.cases.map(item => '<tr><td>'+escape(item.name)+'</td><td>'+item.status+'</td><td>'+item.milliseconds+'</td><td>'+(item.failed?'FAIL':'PASS')+'</td></tr>').join('') + '</table></html>';
}
module.exports={sanitize,junit,html};
