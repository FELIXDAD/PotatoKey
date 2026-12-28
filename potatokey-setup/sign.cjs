// The signing key stays outside the project. Only the public blob is shipped.
const fs=require("fs"), path=require("path"), crypto=require("crypto"), os=require("os");
const root=path.join(os.homedir(),".potatokey"),key=path.join(root,"update-private.pem");
const [,,mode,archive,version,dest,zh,en]=process.argv;
if(mode==="init"){
 fs.mkdirSync(root,{recursive:true,mode:0o700});
 if(!fs.existsSync(key)){
   const k=crypto.generateKeyPairSync("rsa",{modulusLength:3072});
   fs.writeFileSync(key,k.privateKey.export({type:"pkcs8",format:"pem"}),{flag:"wx",mode:0o600});
 }
}
const priv=crypto.createPrivateKey(fs.readFileSync(key));
const jwk=crypto.createPublicKey(priv).export({format:"jwk"});
const e=Buffer.from(jwk.e,"base64url"),n=Buffer.from(jwk.n,"base64url"),hdr=Buffer.alloc(24);
[0x31415352,n.length*8,e.length,n.length].forEach((v,i)=>hdr.writeUInt32LE(v,4*i));
const publicBlob=Buffer.concat([hdr,e,n]).toString("base64");
if(mode==="init"){console.log(publicBlob);process.exit(0)}
if(mode!=="sign"||!/^\d+\.\d+\.\d+$/.test(version))throw Error("Invalid release");
if(!fs.readFileSync(path.join(__dirname,"../potato_motion/distribution.py"),"utf8").includes(publicBlob))throw Error("Signing key mismatch");
const bytes=fs.readFileSync(archive);
const file="PotatoKey-"+version+".zip";
const data=JSON.stringify({product:"PotatoKey",version,file,size:bytes.length,sha256:crypto.createHash("sha256").update(bytes).digest("hex"),notes:{zh:zh||"",en:en||""}});
const signature=crypto.sign("sha256",Buffer.from(data),priv).toString("base64");
fs.mkdirSync(dest,{recursive:true});
fs.copyFileSync(archive,path.join(dest,file));
fs.writeFileSync(path.join(dest,"latest.json"),JSON.stringify({data,signature}));
