import {test,expect} from '@playwright/test';
import {writeFileSync} from 'node:fs';
test('bounded mock scroll measurements and warm route latency',async({page},info)=>{
 await page.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 await page.goto('/?mock&stress');await expect(page.locator('.history-row').first()).toBeVisible();
 const measure=selector=>page.locator(selector).evaluate(async element=>{
  const gaps=[];let previous=performance.now();for(let i=0;i<24;i++){await new Promise(requestAnimationFrame);const now=performance.now();gaps.push(now-previous);previous=now;element.scrollTop+=140;}
  const sorted=[...gaps].sort((a,b)=>a-b);return {frames:gaps.length,meanFrameMs:gaps.reduce((a,b)=>a+b)/gaps.length,p95FrameMs:sorted[Math.floor(sorted.length*.95)],maxFrameMs:Math.max(...gaps)};
 });
 const sidebar=await measure('.history-viewport');await page.getByRole('navigation',{name:'Primary destinations'}).getByRole('button',{name:'Library',exact:true}).click();await expect(page.locator('.library-card').first()).toBeVisible();const library=await measure('.library-grid-scroll');
 await page.keyboard.press('Control+k');await page.getByRole('textbox',{name:'Search commands'}).fill('Models');
 const started=performance.now();await page.keyboard.press('Enter');await expect(page.locator('.model-manager[aria-busy=false]')).toBeVisible();
 const modelsSwitchControllerWallMs=performance.now()-started;
 const result={scope:'Headless Edge, 5000 synthetic chats/images, 24 rAF scroll frames each. Models route time includes mock data arrival and automation overhead. Not native inference or a guarantee of 60fps on every machine.',sidebar,library,modelsSwitchControllerWallMs};writeFileSync(info.outputPath('ui-performance.json'),JSON.stringify(result,null,2));expect(sidebar.frames).toBe(24);expect(library.frames).toBe(24);
});
