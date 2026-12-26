// Dependency-free render and access-state regressions; not a browser layout test.
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {test} = require('node:test');
const source = readFileSync(resolve(__dirname, '../static/app.js'), 'utf8');
function harness() {
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, {innerHTML:'', textContent:'', value:'', style:{}, dataset:{}, childElementCount:0, addEventListener(){}, contains(){return false}, focus(){}});
    return elements.get(id);
  };
  const fixture = {
    '/api/overview': {requests:{completed:3},active:2,activeLimit:8,queued:9,queueLimit:100,backend:'demo',model:'demo-text-model',modelRevision:'demo-v1',tokenUsageAvailable:false},
    '/api/deployments': {deployments:[{status:'ready'}]},
    '/api/models': {models:[{id:'demo-text-model',revision:'demo-v1',backend:'demo'}]},
    '/api/requests': {requests:[{id:'abcdefgh-1234',tenant:'<hostile>',status:'completed',queueMs:4.4}]},
    '/api/workflows': {runs:[{id:'workflow1',name:'Draft, validate, and publish',version:'1.0.0',steps:2,status:'awaiting_approval'}]},
    '/api/approvals': {approvals:[{runId:'workflow1'}]},
    '/api/health': {status:'operational',workflowApprovalsPending:1,failedRequestsLastHour:0,storage:{engine:'SQLite WAL'},gpu:{status:'unavailable'},kvCache:{telemetry:'unavailable'}},
    '/api/events': {events:[]},
  };
  let deny = false;
  const context = vm.createContext({console, document:{getElementById:element,querySelector:element,querySelectorAll:()=>[],body:element('body'),addEventListener(){},activeElement:null},window:{setInterval(){},setTimeout(){},scrollTo(){}},fetch:async path=>({ok:!deny,status:deny?401:200,json:async()=>deny?{error:'Valid operator bearer token required'}:fixture[path]})});
  // Suppress startup polling only: all renderer/API logic comes from the actual app.
  vm.runInContext(source.replace('renderPage();\nrefresh();\nwindow.setInterval(refresh, 3000);',''), context);
  return {fixture,element,run:code=>vm.runInContext(code,context),deny:()=>{deny=true;}};
}
test('live API values, unavailable telemetry, and escaped tenant', async()=>{
  const h=harness(); await h.run('refresh()');
  const html=h.element('page-content').innerHTML;
  assert.match(html,/2<span class="stat-unit">\/ 8/);
  assert.match(html,/9 \/ 100 requests/);
  assert.match(html,/width:25%/);
  assert.match(html,/Generation rate unavailable/);
  assert.match(html,/&lt;hostile&gt;/);
  assert.doesNotMatch(html,/<hostile>/);
  assert.match(html,/Review approvals/);
  assert.match(html,/2 committed steps/);
  assert.equal(h.element('deploy-count').textContent,1);
});
test('empty state and reported throughput are derived, not captured',async()=>{
  const h=harness();
  h.fixture['/api/requests'].requests=[];
  h.fixture['/api/approvals'].approvals=[];
  h.fixture['/api/workflows'].runs=[];
  h.fixture['/api/overview'].requests={};
  h.fixture['/api/overview'].tokenUsageAvailable=true;
  h.fixture['/api/overview'].tokensPerSecond5m=12.5;
  await h.run('refresh()'); const html=h.element('page-content').innerHTML;
  assert.match(html,/No requests yet/);
  assert.match(html,/No workflow runs yet/);
  assert.match(html,/12.50/);
  assert.doesNotMatch(html,/Review approvals|Generation rate unavailable/);
});
test('authentication denial clears protected data and blocks navigation rendering',async()=>{
  const h=harness(); await h.run('refresh()'); h.deny(); await h.run('refresh()');
  assert.match(h.element('page-content').innerHTML,/Operator access required/);
  assert.doesNotMatch(h.element('page-content').innerHTML,/hostile|Active requests/);
  assert.equal(h.run('state.requests.length'),0);
  assert.equal(h.element('queue-count').textContent,'—');
  h.run("setPage('models')");
  assert.match(h.element('page-content').innerHTML,/Operator access required/);
  assert.equal(h.element('heading-actions').innerHTML,'');
});
