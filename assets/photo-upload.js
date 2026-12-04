/* Resize camera images locally before sending them to the private CMS. */
(function(){
  'use strict';
  async function prepare(file){
    if(!/\.(jpe?g|png|webp)$/i.test(file.name)||!['image/jpeg','image/png','image/webp',''].includes(file.type))throw new Error(file.name+': use JPEG, PNG or WebP. Convert HEIC photos to JPEG first.');
    if(file.size>40*1024*1024)throw new Error(file.name+': the original exceeds 40 MB. Export a smaller JPEG first.');
    let source,url;
    try{
      if(typeof createImageBitmap==='function')source=await createImageBitmap(file,{imageOrientation:'from-image'});
      else {url=URL.createObjectURL(file);source=await new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>resolve(image);image.onerror=()=>reject(new Error('decode'));image.src=url;});}
      const width=source.width,height=source.height;
      if(!width||!height||width*height>50_000_000)throw new Error('dimensions');
      const scale=Math.min(1,2000/width,1600/height);
      const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(width*scale));canvas.height=Math.max(1,Math.round(height*scale));
      const context=canvas.getContext('2d');if(!context)throw new Error('canvas');
      context.fillStyle='#ffffff';context.fillRect(0,0,canvas.width,canvas.height);context.drawImage(source,0,0,canvas.width,canvas.height);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',0.9));
      if(!blob||blob.size>12*1024*1024)throw new Error('encode');
      return new File([blob],file.name.replace(/\.[^.]+$/,'.jpg'),{type:'image/jpeg'});
    }catch(error){throw new Error(file.name+': this image could not be prepared. Export a JPEG under 50 megapixels and try again.');}
    finally {if(source&&typeof source.close==='function')source.close();if(url)URL.revokeObjectURL(url);}
  }
  window.BritsmaidPhotoUpload={prepare};
})();
