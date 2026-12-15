import {test,expect} from '@playwright/test';

test('a refused conversation switch keeps the current messages and draft', async ({page}) => {
 await page.addInitScript(() => {
  let native;
  Object.defineProperty(window, '__offlineStudioFixture', {configurable: true, get: () => native, set: bridge => {
   native = bridge;
   const load = bridge.loadChat;
   bridge.loadChat = (id, cb) => id === 'unavailable'
    ? cb(JSON.stringify({error: 'This conversation is no longer available.'}))
    : load(id, cb);
  }});
 });
 await page.goto('/?mock');
 const draft = page.getByRole('textbox', {name: 'Message input'});
 await expect(page.locator('.assistant-message').first()).toBeVisible();
 await draft.fill('Keep this draft here');
 const previous = await page.locator('.assistant-message').first().textContent();
 await page.evaluate(() => window.__offlineStudioFixture.event.emit(JSON.stringify({
  type: 'navigateChat', targetChatId: 'unavailable', messageId: 1,
 })));
 await expect(page.getByText('This conversation is no longer available.')).toBeVisible();
 await expect(draft).toHaveValue('Keep this draft here');
 await page.evaluate(() => window.__offlineStudioFixture.event.emit(JSON.stringify({
  type: 'messages', chatId: 'another-chat', messages: [{id: 123, role: 'assistant', content: 'Late reply from another chat'}],
 })));
 await expect(page.locator('.assistant-message').first()).toHaveText(previous);
});

test('long conversation keeps source targets, manual scroll and copy-code',async({page,context},testInfo)=>{
 await context.grantPermissions(['clipboard-read','clipboard-write']);
 await page.addInitScript(()=>{
  let native;
  Object.defineProperty(window,'__offlineStudioFixture',{configurable:true,get:()=>native,set:bridge=>{
   native=bridge;
   // Seed the DEV fixture before the facade caches its first loadChat call.
   bridge.loadChat=(_id,cb)=>cb(JSON.stringify(window.longFixture||[{id:2,role:'assistant',content:'Initial authored fixture'}]));
  }});
 });
 await page.goto('/?mock');await expect(page.locator('.assistant-message').first()).toBeVisible();
 await page.evaluate(()=>{
  window.longFixture=Array.from({length:400},(_,i)=>({id:1000+i,sourceMessageId:1000+i,role:i%2?'assistant':'user',content:i%2?`Response ${i}\n\n${'Local authored fixture paragraph. '.repeat(10)}\n\n\`\`\`python\nprint(${i})\n\`\`\``:`Request ${i}`}));
  window.__offlineStudioFixture.event.emit(JSON.stringify({type:'chatChanged',id:'long-fixture',messages:window.longFixture}));
 });
 // A long chat mounts its newest messages; the rest come with the button, or when something jumps to one.
 await expect(page.locator('.message-row')).toHaveCount(80);
 await expect(page.getByRole('button',{name:'Show earlier messages (320)'})).toBeAttached();
 await expect(page.locator('.message-row').first()).toHaveCSS('content-visibility','auto');
 await expect(page.locator('.message-row').last()).toHaveCSS('content-visibility','visible');
 const viewport=page.locator('.conversation-viewport');
 await viewport.evaluate(e=>{e.scrollTop=0;e.dispatchEvent(new Event('scroll'));});
 await page.evaluate(()=>window.__offlineStudioFixture.event.emit(JSON.stringify({type:'append',chatId:'long-fixture',id:1399,text:' STREAMED-SENTINEL'})));
 await expect(page.locator('.message-row').last()).toContainText('STREAMED-SENTINEL');
 expect(await viewport.evaluate(e=>e.scrollTop)).toBeLessThan(5);
 await page.evaluate(()=>{
  window.__offlineStudioFixture.event.emit(JSON.stringify({type:'navigateChat',targetChatId:'long-fixture',messageId:1101}));
 });
 const target=page.locator('[data-source-message="1101"]');
 await expect(target).toBeInViewport({timeout:5000});
 await target.getByRole('button',{name:'Copy code',exact:true}).click();
 await expect.poll(()=>page.evaluate(()=>navigator.clipboard.readText())).toContain('print(101)');
 await page.screenshot({path:testInfo.outputPath('long-chat.png')});
 await page.getByRole('textbox',{name:'Message input'}).focus();
 await expect(page.getByRole('textbox',{name:'Message input'})).toBeFocused();
});

test('long conversation retains streaming Stop and scroll-to-bottom',async({page})=>{
 await page.goto('/?mock');await expect(page.locator('.assistant-message').first()).toBeVisible();
 await page.evaluate(()=>window.__offlineStudioFixture.event.emit(JSON.stringify({type:'chatChanged',id:'fixture-0',messages:Array.from({length:200},(_,i)=>({id:2000+i,role:i%2?'assistant':'user',content:'Authored long conversation '+i}))})));
 await expect(page.locator('.message-row')).toHaveCount(80);
 await page.getByRole('button',{name:'Show earlier messages (120)'}).click();
 await expect(page.locator('.message-row')).toHaveCount(160);
 await page.locator('.conversation-viewport').evaluate(e=>{e.scrollTop=0;e.dispatchEvent(new Event('scroll'));});
 await page.getByRole('button',{name:'Jump to latest',exact:true}).click();
 await expect.poll(()=>page.locator('.conversation-viewport').evaluate(e=>e.scrollHeight-e.scrollTop-e.clientHeight)).toBeLessThan(5);
 await page.getByRole('textbox',{name:'Message input'}).fill('Synthetic streaming continuation');
 await page.getByRole('button',{name:'Send message',exact:true}).click();
 await page.getByRole('button',{name:'Stop generation'}).click();
 await expect(page.getByRole('button',{name:'Stop generation'})).toBeHidden();
 await expect(page.locator('.message-row').last()).toHaveCSS('content-visibility','visible');
});
