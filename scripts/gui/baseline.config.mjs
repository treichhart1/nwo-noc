// Test-only loopback server for the exact reviewed baseline frontend build.
// /api is forwarded to the same disposable application; no response substitution.
export default {
 root: process.env.NOC137A_BEFORE_ROOT,
 preview: {host:'127.0.0.1',port:18091,strictPort:true,proxy:{'/api':{target:'http://127.0.0.1:18090'}}},
}
