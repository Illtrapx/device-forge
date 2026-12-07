"use strict";
const element = id => document.getElementById(id);
element("print").onclick = () => window.print();
document.documentElement.classList.add("js-enabled");

const circuit = element("circuit");
if (circuit) {
  const nets = new Map();
  let selected;
  for (const pin of circuit.querySelectorAll("[data-net]")) {
    if (!nets.has(pin.dataset.net)) nets.set(pin.dataset.net, []);
    nets.get(pin.dataset.net).push(pin);
  }
  function highlight(name, active) {
    for (const pin of nets.get(name) || []) {
      pin.parentElement.classList.toggle("active", active);
      pin.setAttribute("aria-pressed", String(active));
    }
  }
  circuit.onclick = event => {
    const pin = event.target.closest("[data-net]");
    if (!pin) return;
    highlight(selected, false);
    selected = selected === pin.dataset.net ? undefined : pin.dataset.net;
    highlight(selected, true);
  };
}

function unpack(value, Type) {
  if (Uint8Array.fromBase64) return new Type(Uint8Array.fromBase64(value).buffer);
  const raw = atob(value), bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return new Type(bytes.buffer);
}

function readMesh(data) {
  const points = unpack(data.vertices, Float32Array);
  const faces = unpack(data.faces, data.indexBytes === 2 ? Uint16Array : Uint32Array);
  const low = [Infinity,Infinity,Infinity], high = [-Infinity,-Infinity,-Infinity];
  for (let i = 0; i < points.length; i++) {
    const k = i % 3;
    low[k] = Math.min(points[i],low[k]);
    high[k] = Math.max(points[i],high[k]);
  }
  const center = low.map((x,i) => (x+high[i])/2);
  const spans = low.map((x,i) => high[i]-x);
  return {points, faces, center, spans, extent: Math.hypot(...spans)};
}

// Scalar fields are flat per triangle. CAD uses indexed drawing and a constant material.
function gpuRenderer(gl) {
  const program = gl.createProgram();
  function attach(type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  attach(gl.VERTEX_SHADER, `#version 300 es
    in vec3 position;
    in float tone;
    uniform vec3 origin, scale;
    uniform vec4 angles;
    out float shade;
    out vec3 view;
    void main() {
      vec3 p = position - origin;
      float d = p.x * angles.y + p.y * angles.x;
      view = vec3(p.x*angles.x-p.y*angles.y, p.z*angles.z+d*angles.w, p.z*angles.w-d*angles.z);
      gl_Position = vec4(view*scale,1.);
      shade = tone;
    }`);
  attach(gl.FRAGMENT_SHADER, `#version 300 es
    precision highp float;
    in float shade;
    in vec3 view;
    uniform bool field;
    out vec4 pixel;
    void main() {
      vec3 n = normalize(cross(dFdx(view),dFdy(view)));
      float light = .42+.58*abs(dot(n,vec3(-.30,.55,.78)));
      pixel = vec4(vec3(field ? shade : light),1.);
    }`);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  gl.enable(gl.DEPTH_TEST);
  const positions = gl.createBuffer(), tones = gl.createBuffer(), indices = gl.createBuffer();
  const position = gl.getAttribLocation(program,"position"), tone = gl.getAttribLocation(program,"tone");
  const loc = name => gl.getUniformLocation(program,name);
  const origin = loc("origin"), scale = loc("scale"), angles = loc("angles"), field = loc("field");
  gl.enableVertexAttribArray(position);
  let count, indexType, indexed;
  return {
    upload(mesh, shades) {
      count = mesh.faces.length;
      indexed = !shades;
      let points = mesh.points;
      if (shades) {
        points = new Float32Array(count*3);
        const perCorner = new Uint8Array(count);
        for (let i = 0; i < count; i++) {
          const start = mesh.faces[i]*3;
          points[i*3] = mesh.points[start];
          points[i*3+1] = mesh.points[start+1];
          points[i*3+2] = mesh.points[start+2];
          perCorner[i] = shades[Math.floor(i/3)];
        }
        gl.bindBuffer(gl.ARRAY_BUFFER, tones);
        gl.bufferData(gl.ARRAY_BUFFER, perCorner, gl.STATIC_DRAW);
        gl.enableVertexAttribArray(tone);
        gl.vertexAttribPointer(tone,1,gl.UNSIGNED_BYTE,true,0,0);
      } else {
        gl.disableVertexAttribArray(tone);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, indices);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.faces, gl.STATIC_DRAW);
        indexType = mesh.faces.BYTES_PER_ELEMENT === 2 ? gl.UNSIGNED_SHORT : gl.UNSIGNED_INT;
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, positions);
      gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
      gl.vertexAttribPointer(position,3,gl.FLOAT,false,0,0);
      gl.uniform3fv(origin,mesh.center);
      gl.uniform1i(field,!indexed);
    },
    draw(canvas,w,h,size,extent,yaw,pitch) {
      gl.viewport(0,0,canvas.width,canvas.height);
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.uniform3f(scale,2*size/w,2*size/h,-1.8/extent);
      gl.uniform4f(angles,Math.cos(yaw),Math.sin(yaw),Math.cos(pitch),Math.sin(pitch));
      if (indexed) gl.drawElements(gl.TRIANGLES,count,indexType,0);
      else gl.drawArrays(gl.TRIANGLES,0,count);
    }
  };
}

function drawSoftware(context, mesh, shades, w, h, size, yaw, pitch) {
  const {points, faces, center} = mesh;
  const c = Math.cos(yaw), s = Math.sin(yaw), a = Math.cos(pitch), b = Math.sin(pitch);
  const projected = new Float32Array(points.length);
  for (let i = 0; i < points.length; i += 3) {
    const x = points[i] - center[0], y = points[i+1] - center[1], z = points[i+2] - center[2];
    const depth = x*s+y*c;
    projected[i] = w/2 + size*(x*c-y*s);
    projected[i+1] = h/2 - size*(z*a+depth*b);
    projected[i+2] = size*(z*b-depth*a);
  }
  const triangles = [];
  for (let i = 0; i < faces.length; i += 3) {
    const u = faces[i]*3, v = faces[i+1]*3, t = faces[i+2]*3;
    const dx = projected[v]-projected[u], dy = projected[v+1]-projected[u+1], dz = projected[v+2]-projected[u+2];
    const ex = projected[t]-projected[u], ey = projected[t+1]-projected[u+1], ez = projected[t+2]-projected[u+2];
    const nx = dy*ez-dz*ey, ny = dz*ex-dx*ez, nz = dx*ey-dy*ex;
    if (!shades && nz >= 0) continue;
    const light = .42 + .58 * Math.abs((-.30*nx-.55*ny+.78*nz) / (Math.hypot(nx,ny,nz) || 1));
    const grey = shades ? shades[i/3] : Math.round(255*light);
    triangles.push({u,v,t,z:projected[u+2]+projected[v+2]+projected[t+2],grey});
  }
  triangles.sort((left,right) => left.z-right.z);
  context.clearRect(0,0,w,h);
  context.lineWidth = .6;
  for (const {u,v,t,grey} of triangles) {
    context.fillStyle = context.strokeStyle = "rgb("+grey+","+grey+","+grey+")";
    context.beginPath();
    context.moveTo(projected[u],projected[u+1]);
    context.lineTo(projected[v],projected[v+1]);
    context.lineTo(projected[t],projected[t+1]);
    context.closePath();
    context.fill();
    context.stroke();
  }
}

function startViewer() {
  const payload = element("model");
  const model = JSON.parse(payload.textContent);
  payload.remove();
  const canvas = document.querySelector("canvas");
  const gl = canvas.getContext("webgl2", {alpha:true, antialias:true});
  const gpu = gl && gpuRenderer(gl);
  const context = gpu ? null : canvas.getContext("2d");
  if (!gpu && !context) return;
  const cad = readMesh(model);
  const positions = {reset:[-.58,.52], front:[0,0], top:[0,Math.PI/2]};
  let surface, mesh, shades, yaw, pitch, fitAngles, zoom = 1, drag, requested = false;

  function draw() {
    requested = false;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const dpi = Math.min(devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w*dpi) || canvas.height !== Math.round(h*dpi)) {
      canvas.width = Math.round(w*dpi);
      canvas.height = Math.round(h*dpi);
    }
    const [ax, ay] = fitAngles;
    const [sx, sy, sz] = mesh.spans;
    const fitWidth = sx*Math.abs(Math.cos(ax)) + sy*Math.abs(Math.sin(ax));
    const depth = sx*Math.abs(Math.sin(ax)) + sy*Math.abs(Math.cos(ax));
    const fitHeight = sz*Math.abs(Math.cos(ay)) + depth*Math.abs(Math.sin(ay));
    const size = Math.min(w*.83/(fitWidth || 1e-9), h*.82/(fitHeight || 1e-9))*zoom;
    if (gpu) gpu.draw(canvas,w,h,size,mesh.extent,yaw,pitch);
    else {
      context.setTransform(dpi,0,0,dpi,0,0);
      drawSoftware(context,mesh,shades,w,h,size,yaw,pitch);
    }
  }
  function redraw() {
    if (!requested) requestAnimationFrame(draw);
    requested = true;
  }
  function loadSurface() {
    const field = model.fields[element("field").value];
    if (field) {
      if (surface !== field.surface) mesh = readMesh(model.fields[field.surface].mesh);
      surface = field.surface;
      const values = unpack(field.values, Float32Array);
      const gain = 159/(field.max-field.min || 1);
      shades = Uint8Array.from(values, v => Math.round(96+(v-field.min)*gain));
    } else {
      surface = undefined;
      mesh = cad;
      shades = null;
    }
    element("scale").textContent = field ? field.legend : "";
    if (gpu) gpu.upload(mesh,shades);
    redraw();
  }
  function markView(id) {
    for (const name of Object.keys(positions)) element(name).setAttribute("aria-pressed",String(name===id));
  }
  for (const [id,angles] of Object.entries(positions)) {
    element(id).onclick = () => {
      fitAngles = angles;
      [yaw,pitch] = angles;
      zoom = 1;
      markView(id);
      redraw();
    };
  }
  function magnify(ratio) {
    zoom = Math.min(8, Math.max(.2, zoom*ratio));
    redraw();
  }
  canvas.onpointerdown = event => {
    canvas.setPointerCapture(event.pointerId);
    drag = [event.clientX,event.clientY];
  };
  canvas.onpointermove = event => {
    if (!drag) return;
    yaw += (event.clientX-drag[0])*.009;
    pitch += (event.clientY-drag[1])*.009;
    drag = [event.clientX,event.clientY];
    markView(null);
    redraw();
  };
  canvas.onlostpointercapture = () => { drag = null; };
  canvas.onkeydown = event => {
    const moves = {ArrowLeft:[-.15,0], ArrowRight:[.15,0], ArrowUp:[0,.15], ArrowDown:[0,-.15]};
    if (moves[event.key]) {
      event.preventDefault();
      yaw += moves[event.key][0];
      pitch += moves[event.key][1];
      markView(null);
      redraw();
    } else if (event.key === "+" || event.key === "-") {
      event.preventDefault();
      magnify(event.key === "+" ? 1.2 : 1/1.2);
    }
  };
  element("in").onclick = () => magnify(1.2);
  element("out").onclick = () => magnify(1/1.2);
  element("field").onchange = loadSurface;
  new ResizeObserver(redraw).observe(canvas);
  element("reset").click();
  loadSurface();
  document.documentElement.classList.add("viewer-ready");
  canvas.addEventListener("webglcontextlost", () => document.documentElement.classList.remove("viewer-ready"));
}

try {
  startViewer();
} catch (error) {
  console.warn("Showing the static model views because the interactive renderer could not start.", error);
}
