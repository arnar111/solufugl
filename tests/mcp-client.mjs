// Interoperability check using the published MCP SDK, with a fresh test folder.
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { randomBytes } from 'node:crypto';
import { strict as assert } from 'node:assert';
import { createInterface } from 'node:readline';
import { mkdtempSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';

const python = process.env.PYTHON || 'python';
const program = process.env.SOLUFUGL_PROGRAM ? [process.env.SOLUFUGL_PROGRAM] : ['-m','solufugl'];
const folder = mkdtempSync(join(process.env.TEST_TEMP || tmpdir(), 'mcp-'));
const token = randomBytes(32).toString('hex');
const env = {...process.env, SOLUFUGL_HOME:folder,SOLUFUGL_MCP_TOKEN:token,PYTHONUTF8:'1'};
async function test(transport,label){
  const client = new Client({name:'solufugl-test',version:'1.0.0'});
  try{
    await client.connect(transport);
    const {tools} = await client.listTools();
    assert(tools.some(t=>t.name==='solufugl_leit'));
    assert(!tools.some(t=>/approve|send|samthykk|config/i.test(t.name)));
    const call = (name,args={})=>client.callTool({name:'solufugl_'+name,arguments:args});
    const response=await call('leit',{q:'kaffihús á Akureyri',limit:2});
    assert.equal(response.structuredContent.rows.length,2);
    const first=response.structuredContent.rows[0];
    const saved=await call('vista',{ids:[first.id]});
    assert.equal(saved.structuredContent.added,label==='stdio'?1:0);
    const overview=await call('yfirlit');
    assert.equal(overview.structuredContent.status.leads,1);
    assert.equal((await call('send',{id:1})).isError,true);
    console.log(label,tools.length,'tools, search, save, shared state, prohibited send OK');
  }finally{await client.close();}
}
await test(new StdioClientTransport({command:python,args:[...program,'mcp'],env}),'stdio');
const child=spawn(python,[...program,'bridge','--port','0'],{env,windowsHide:true,stdio:['ignore','pipe','inherit']});
try{
  const lines=createInterface({input:child.stdout});
  const url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(new Error('No listener')),15000);
    lines.on('line',line=>{if(line.startsWith('http://')) {clearTimeout(timer);resolve(line.trim())}});
  });
  assert.equal((await fetch(url,{method:'POST'})).status,401);
  await test(new StreamableHTTPClientTransport(new URL(url),{requestInit:{headers:{Authorization:'Bearer '+token}}}),'HTTP');
}finally{
  child.kill();
  if (child.exitCode===null && child.signalCode===null) await once(child,'exit');
}

