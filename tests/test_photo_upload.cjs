const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
function setup(width=4032,height=3024,fail=false){
 const canvas={width:0,height:0,getContext(){return {fillRect(){},drawImage(){}};},toBlob(done,type,quality){assert.equal(type,'image/jpeg');assert.equal(quality,0.9);done(fail?null:{size:100000});}};
 const source={width,height,closed:false,close(){this.closed=true;}};
 const context={window:{},document:{createElement(){return canvas;}},createImageBitmap:async()=>source,File:class{constructor(parts,name,options){this.name=name;this.type=options.type;this.size=parts[0].size;}}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/photo-upload.js'),'utf8'),context);
 return {prepare:context.window.BritsmaidPhotoUpload.prepare,canvas,source};
}
test('12-megapixel camera photos resize below server pixel and byte limits',async()=>{
 const x=setup();const photo=await x.prepare({name:'room.jpeg',type:'image/jpeg',size:5000000});
 assert.equal(x.canvas.width,2000);assert.equal(x.canvas.height,1500);assert.equal(photo.type,'image/jpeg');assert.equal(photo.name,'room.jpg');assert(photo.size<12*1024*1024);assert(x.source.closed);
});
test('portrait photos keep aspect ratio and small images are not enlarged',async()=>{
 const portrait=setup(3024,4032);await portrait.prepare({name:'room.png',type:'image/png',size:1000});assert.equal(portrait.canvas.height,1600);assert.equal(portrait.canvas.width,1200);
 const small=setup(400,200);await small.prepare({name:'room.webp',type:'image/webp',size:1000});assert.equal(small.canvas.width,400);assert.equal(small.canvas.height,200);
});
test('HEIC, oversized originals and failed encodes give actionable errors',async()=>{
 await assert.rejects(setup().prepare({name:'room.heic',type:'image/heic',size:100}),/Convert HEIC/);
 await assert.rejects(setup().prepare({name:'room.jpg',type:'image/jpeg',size:41*1024*1024}),/40 MB/);
 const huge=setup(10000,10000);await assert.rejects(huge.prepare({name:'room.jpg',type:'image/jpeg',size:100}),/50 megapixels/);assert(huge.source.closed);
 const broken=setup(1000,1000,true);await assert.rejects(broken.prepare({name:'room.jpg',type:'image/jpeg',size:100}),/could not be prepared/);assert(broken.source.closed);
});
test('batch uploads retain successes and continue after an individual file fails',async()=>{
 const code=fs.readFileSync(path.join(__dirname,'../assets/admin.js'),'utf8');const start=code.indexOf('  async function uploadFiles('),end=code.indexOf("  $('#property-photo-upload')",start);
 const uploaded=[],progress=[];const context={window:{BritsmaidPhotoUpload:{prepare:async file=>{if(file.bad)throw new Error('broken.jpg: invalid image');return file;}}},content:{media:[]},FormData:class{set(){}},api:async()=>({url:'/media/test.webp'})};
 vm.runInNewContext(code.slice(start,end)+'\nglobalThis.uploadBatch=uploadFiles;',context);
 await assert.rejects(context.uploadBatch([{name:'one.jpg'},{name:'broken.jpg',bad:true},{name:'three.jpg'}],'Room',p=>uploaded.push(p),m=>progress.push(m)),/2 of 3 photographs uploaded/);
 assert.equal(uploaded.length,2);assert.equal(context.content.media.length,2);assert.equal(progress.length,3);
});
