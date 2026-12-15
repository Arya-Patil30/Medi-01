import React, { useRef, useState, useEffect } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import * as THREE from 'three';

class CanvasErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  componentDidCatch(err) {
    console.error('3D Canvas boundary caught error:', err);
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="flex flex-col items-center justify-center h-full text-slate-300 text-xs gap-2 p-6">
          <p className="font-bold text-white">3D View Reloaded</p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false })}
            className="px-3 py-1.5 rounded-xl bg-sky-600 text-white font-bold"
          >
            Restore 3D Canvas
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

const ORGAN_CAMERA_PRESETS = {
  brain: { target: [0, 1.65, 0], pos: [0.35, 1.75, 2.2] },
  heart: { target: [0.08, 0.55, 0.12], pos: [0.38, 0.70, 2.05] },
  lungs: { target: [0, 0.52, 0], pos: [0, 0.68, 2.5] },
  liver: { target: [0.24, 0.18, 0.14], pos: [0.55, 0.34, 2.25] },
  stomach: { target: [-0.18, 0.16, 0.16], pos: [-0.45, 0.32, 2.25] },
  pancreas: { target: [0.02, 0.04, 0.08], pos: [0.25, 0.22, 2.15] },
  kidneys: { target: [0, 0.02, -0.14], pos: [0, 0.22, -2.35] },
  intestines: { target: [0, -0.34, 0.12], pos: [0, -0.15, 2.45] },
  bones: { target: [0, 0.2, 0], pos: [0, 0.8, 4.4] }
};

function detectTargetBonePart(pathologyData) {
  if (!pathologyData) return null;
  // Never guess a bone part from regex when region verification failed or is uncertain
  const isBlockedOrUncertain =
    pathologyData?.validation?.status === 'failed_blocked' ||
    String(pathologyData?.anatomical_region || '').toLowerCase() === 'uncertain' ||
    String(pathologyData?.severity || '').toLowerCase().includes('verification');
  if (isBlockedOrUncertain && !pathologyData.bone_part && !pathologyData.canvas_bone_part) {
    return null;
  }

  const rawPart = pathologyData.canvas_bone_part || pathologyData.bone_part;
  if (rawPart) {
    const p = String(rawPart).trim().toLowerCase();
    const aliasMap = {
      wrist: 'forearm',
      fingers: 'hand',
      palm: 'hand',
      ankle: 'foot',
      toes: 'foot',
      elbow: 'arm',
      shoulder: 'arm',
      pelvis: 'femur',
      chest: 'ribs',
      uncertain: null,
      general: null,
    };
    return Object.prototype.hasOwnProperty.call(aliasMap, p) ? aliasMap[p] : p;
  }
  if (isBlockedOrUncertain) return null;

  const detailsStr = Array.isArray(pathologyData.pathological_details)
    ? pathologyData.pathological_details.map(d => `${d.region || ''} ${d.finding || ''}`).join(' ')
    : '';
  const txt = `${pathologyData.organ_display || ''} ${pathologyData.condition_name || ''} ${pathologyData.primary_finding || ''} ${detailsStr}`
    .toLowerCase()
    .replace(/[_\-/\\.]+/g, ' ');

  if (/\b(thumb|first metacarpal|1st metacarpal|bennett|rolando|gamekeeper)\b/.test(txt)) return 'thumb';
  if (/\b(hand|finger|fingers|palm|metacarpal|metacarpals|phalanx|phalanges|carpal|carpals|scaphoid|lunate|knuckle|boxer)\b/.test(txt)) return 'hand';
  if (/\b(wrist|radius|ulna|forearm|colles)\b/.test(txt)) return 'forearm';
  if (/\b(humerus|upper arm|arm|elbow|shoulder|clavicle|collarbone|scapula)\b/.test(txt)) return 'arm';
  if (/\b(femur|thigh|hip|femoral)\b/.test(txt)) return 'femur';
  if (/\b(knee|patella|kneecap|acl|meniscus)\b/.test(txt)) return 'knee';
  if (/\b(tibia|fibula|shin|lower leg|leg)\b/.test(txt)) return 'lower_leg';
  if (/\b(foot|ankle|heel|calcaneus|toe|toes|tarsal)\b/.test(txt)) return 'foot';
  if (/\b(spine|spinal|vertebra|vertebrae|lumbar|cervical|thoracic|disc)\b/.test(txt)) return 'spine';
  if (/\b(rib|ribs|ribcage|sternum)\b/.test(txt)) return 'ribs';
  if (/\b(skull|cranium|mandible|jaw)\b/.test(txt)) return 'skull';
  return 'general';
}

function getBoneCameraPreset(bonePart, isLeftSide) {
  const sx = isLeftSide ? 1 : -1;
  const presets = {
    thumb: { target: [sx * 0.84, -0.27, 0.02], pos: [sx * 1.08, -0.18, 0.92] },
    hand: { target: [sx * 0.82, -0.25, 0], pos: [sx * 1.15, -0.08, 1.42] },
    forearm: { target: [sx * 0.82, 0.08, 0], pos: [sx * 1.22, 0.22, 1.55] },
    arm: { target: [sx * 0.82, 0.62, 0], pos: [sx * 1.35, 0.78, 1.9] },
    femur: { target: [sx * 0.26, -1.08, 0], pos: [sx * 0.45, -0.88, 2.2] },
    knee: { target: [sx * 0.26, -1.40, 0], pos: [sx * 0.45, -1.20, 2.0] },
    lower_leg: { target: [sx * 0.26, -1.80, 0], pos: [sx * 0.45, -1.60, 2.2] },
    foot: { target: [sx * 0.26, -2.20, 0.06], pos: [sx * 0.5, -1.95, 1.85] },
    spine: { target: [0, 0.5, -0.15], pos: [0.9, 0.65, -2.2] },
    ribs: { target: [0, 0.68, 0.15], pos: [0.4, 0.85, 2.2] },
    skull: { target: [0, 1.66, -0.02], pos: [0.58, 1.78, 1.85] },
    general: { target: [0, 0.2, 0], pos: [0, 0.8, 4.4] }
  };
  return presets[bonePart] || presets.general;
}

const BONE_REGION_OPTIONS = [
  { id: 'thumb', label: 'Thumb (1st Ray)', label_hi: 'अंगूठा (Thumb)', label_mr: 'अंगठा (Thumb)', display: 'Thumb (1st Metacarpal / Phalanx)', display_hi: 'अंगूठा (1st Metacarpal)', display_mr: 'अंगठा (१ला मेटाकार्पल)' },
  { id: 'hand', label: 'Hand / Fingers', label_hi: 'हाथ / उंगलियां', label_mr: 'हात / बोटे', display: 'Hand (Metacarpals / Phalanges)', display_hi: 'हाथ (Metacarpals / Phalanges)', display_mr: 'हात व बोटे (मेटाकार्पल्स)' },
  { id: 'forearm', label: 'Wrist / Forearm', label_hi: 'कलाई / अग्रबाहु', label_mr: 'मनगट / हात', display: 'Wrist / Forearm (Radius & Ulna)', display_hi: 'कलाई / अग्रबाहु (Radius & Ulna)', display_mr: 'मनगट / हात (रेडियस व अल्ना)' },
  { id: 'arm', label: 'Upper Arm', label_hi: 'ऊपरी बांह', label_mr: 'दंड / खांदा', display: 'Upper Arm / Shoulder (Humerus / Clavicle)', display_hi: 'ऊपरी बांह / कंधा (Humerus)', display_mr: 'दंड / खांदा (ह्युमरस)' },
  { id: 'femur', label: 'Femur / Thigh', label_hi: 'जांघ (Femur)', label_mr: 'मांडी (Femur)', display: 'Femur (Thigh Bone)', display_hi: 'जांघ की हड्डी (Femur)', display_mr: 'मांडीचे हाड (फीमर)' },
  { id: 'knee', label: 'Knee', label_hi: 'घुटना', label_mr: 'गुडघा', display: 'Knee Joint (Patella)', display_hi: 'घुटने का जोड़ (Patella)', display_mr: 'गुडघ्याचा सांधा (पटेला)' },
  { id: 'lower_leg', label: 'Lower Leg', label_hi: 'निचला पैर', label_mr: 'नडगी / पाय', display: 'Tibia / Fibula (Lower Leg)', display_hi: 'निचला पैर (Tibia / Fibula)', display_mr: 'नडगी (टिबिया व फिबुला)' },
  { id: 'foot', label: 'Foot / Ankle', label_hi: 'पैर / टखना', label_mr: 'पाऊल / घोटा', display: 'Foot / Ankle Bones', display_hi: 'पैर / टखने की हड्डियां', display_mr: 'पाऊल / घोट्याची हाडे' },
  { id: 'spine', label: 'Spine', label_hi: 'रीढ़ की हड्डी', label_mr: 'पाठीचा कणा', display: 'Spinal Column (Vertebrae)', display_hi: 'रीढ़ की हड्डी (Vertebrae)', display_mr: 'पाठीचा कणा (मणके)' },
  { id: 'ribs', label: 'Ribs', label_hi: 'पसलियां', label_mr: 'बरगड्या', display: 'Thoracic Ribcage / Sternum', display_hi: 'पसलियां / छाती की हड्डी', display_mr: 'बरगड्या / छातीचा सांगाडा' },
  { id: 'skull', label: 'Skull / Jaw', label_hi: 'खोपड़ी / जबड़ा', label_mr: 'कवटी / जबडा', display: 'Cranium / Facial Bones', display_hi: 'खोपड़ी / जबड़े की हड्डी', display_mr: 'कवटी / चेहऱ्याची हाडे' }
];

function CameraFocusController({ organ, bonePart, isLeftSide, focusKey, controlsRef }) {
  const { camera } = useThree();

  useEffect(() => {
    const preset = organ === 'bones' && bonePart
      ? getBoneCameraPreset(bonePart, isLeftSide)
      : (ORGAN_CAMERA_PRESETS[organ] || { target: [0, 0.6, 0], pos: [0, 0.8, 4.4] });
    const applyFocus = () => {
      camera.position.set(...preset.pos);
      if (controlsRef.current) {
        controlsRef.current.target.set(...preset.target);
        controlsRef.current.update();
      } else {
        camera.lookAt(...preset.target);
      }
    };
    applyFocus();
    const raf = requestAnimationFrame(applyFocus);
    return () => cancelAnimationFrame(raf);
  }, [organ, bonePart, isLeftSide, focusKey, camera, controlsRef]);

  return null;
}

// Procedural cortical bone micro-grain bump + organic mineral albedo textures
let _cachedBoneBumpTex = null;
let _cachedBoneAlbedoTex = null;
function getBoneBumpTexture() {
  if (_cachedBoneBumpTex) return _cachedBoneBumpTex;
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#808080';
  ctx.fillRect(0, 0, 128, 128);
  for (let i = 0; i < 820; i++) {
    const x = (i * 37) % 128;
    const y = (i * 73) % 128;
    const h = 6 + (i % 16);
    const v = 98 + ((i * 19) % 58);
    ctx.fillStyle = `rgb(${v},${v},${v})`;
    ctx.fillRect(x, y, 1.4, h);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(2, 4);
  _cachedBoneBumpTex = tex;
  return tex;
}

function getBoneAlbedoTexture() {
  if (_cachedBoneAlbedoTex) return _cachedBoneAlbedoTex;
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d');
  const grad = ctx.createLinearGradient(0, 0, 0, 128);
  grad.addColorStop(0, '#dcd0b8');
  grad.addColorStop(0.18, '#f5eedc');
  grad.addColorStop(0.5, '#fbf6ea');
  grad.addColorStop(0.82, '#f2ead6');
  grad.addColorStop(1, '#d8cab0');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 128, 128);
  for (let i = 0; i < 360; i++) {
    const x = (i * 41) % 128;
    const y = (i * 67) % 128;
    const w = 1 + (i % 2);
    const h = 8 + (i % 18);
    ctx.fillStyle = i % 2 === 0 ? 'rgba(182,164,132,0.14)' : 'rgba(255,252,244,0.16)';
    ctx.fillRect(x, y, w, h);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  _cachedBoneAlbedoTex = tex;
  return tex;
}

// Sculpted anatomical elliptical 3D rib curve sweeping from thoracic spine to costal margin
function createAnatomicalRibCurve(side, yBack, width, depthBack, depthFront, droop, reachFront = 0.92) {
  const s = side; // -1 right, +1 left
  return new THREE.CatmullRomCurve3([
    new THREE.Vector3(s * 0.08, yBack, -depthBack),
    new THREE.Vector3(s * (width * 0.56), yBack - droop * 0.12, -depthBack - 0.04),
    new THREE.Vector3(s * width, yBack - droop * 0.45, -0.02),
    new THREE.Vector3(s * (width * 0.88), yBack - droop * 0.82, depthFront * 0.72),
    new THREE.Vector3(s * (width * (1.0 - reachFront * 0.68)), yBack - droop, depthFront * reachFront)
  ]);
}

// Sculpted anatomical long bone profile (flared proximal/distal epiphyses + slender diaphysis shaft)
function createLongBoneGeometry(length = 0.6, rMid = 0.032, rProx = 0.056, rDist = 0.052) {
  const pts = [];
  const steps = 18;
  for (let i = 0; i <= steps; i++) {
    const t = i / steps; // 0 = bottom (distal), 1 = top (proximal)
    const y = (t - 0.5) * length;
    let r;
    if (t < 0.06) {
      r = rDist * Math.sin((t / 0.06) * (Math.PI / 2)) * 0.98;
    } else if (t > 0.94) {
      r = rProx * Math.sin(((1 - t) / 0.06) * (Math.PI / 2)) * 0.98;
    } else if (t < 0.25) {
      const k = (0.25 - t) / 0.19;
      r = rMid + (rDist - rMid) * Math.pow(k, 1.6);
    } else if (t > 0.75) {
      const k = (t - 0.75) / 0.19;
      r = rMid + (rProx - rMid) * Math.pow(k, 1.6);
    } else {
      r = rMid * (0.96 + 0.06 * Math.abs(t - 0.5));
    }
    pts.push(new THREE.Vector2(Math.max(0.001, r), y));
  }
  return new THREE.LatheGeometry(pts, 20);
}

// Smooth curved pelvic iliac wing blade
function createIliacWingGeometry() {
  const shape = new THREE.Shape();
  shape.moveTo(-0.08, -0.14);
  shape.bezierCurveTo(-0.18, -0.05, -0.22, 0.08, -0.12, 0.16);
  shape.bezierCurveTo(-0.02, 0.21, 0.13, 0.17, 0.16, 0.06);
  shape.bezierCurveTo(0.17, -0.04, 0.10, -0.13, 0.02, -0.16);
  shape.closePath();
  return new THREE.ExtrudeGeometry(shape, {
    depth: 0.028,
    bevelEnabled: true,
    bevelThickness: 0.014,
    bevelSize: 0.012,
    bevelSegments: 4,
    curveSegments: 16
  });
}

// Striated muscle myofibril texture (directional crimson fascicles + pale tendon transition)
let _cachedMuscleAlbedoTex = null;
let _cachedMuscleBumpTex = null;
function getMuscleTextures() {
  if (_cachedMuscleAlbedoTex && _cachedMuscleBumpTex) {
    return { albedo: _cachedMuscleAlbedoTex, bump: _cachedMuscleBumpTex };
  }
  if (typeof document === 'undefined') return { albedo: null, bump: null };

  const cAlb = document.createElement('canvas');
  cAlb.width = 128;
  cAlb.height = 128;
  const ctxA = cAlb.getContext('2d');
  const gA = ctxA.createLinearGradient(0, 0, 0, 128);
  gA.addColorStop(0, '#e2d7c5');   // Proximal tendon insertion
  gA.addColorStop(0.16, '#991b1b');
  gA.addColorStop(0.5, '#b91c1c');
  gA.addColorStop(0.84, '#991b1b');
  gA.addColorStop(1, '#e2d7c5');   // Distal tendon insertion
  ctxA.fillStyle = gA;
  ctxA.fillRect(0, 0, 128, 128);
  for (let x = 0; x < 128; x += 3) {
    ctxA.fillStyle = x % 6 === 0 ? 'rgba(254,202,202,0.16)' : 'rgba(69,10,10,0.22)';
    ctxA.fillRect(x, 12, 1, 104);
  }

  const cBmp = document.createElement('canvas');
  cBmp.width = 128;
  cBmp.height = 128;
  const ctxB = cBmp.getContext('2d');
  ctxB.fillStyle = '#808080';
  ctxB.fillRect(0, 0, 128, 128);
  for (let x = 0; x < 128; x += 2) {
    const v = 90 + ((x * 29) % 75);
    ctxB.fillStyle = `rgb(${v},${v},${v})`;
    ctxB.fillRect(x, 0, 1, 128);
  }

  _cachedMuscleAlbedoTex = new THREE.CanvasTexture(cAlb);
  _cachedMuscleAlbedoTex.wrapS = THREE.RepeatWrapping;
  _cachedMuscleAlbedoTex.wrapT = THREE.ClampToEdgeWrapping;

  _cachedMuscleBumpTex = new THREE.CanvasTexture(cBmp);
  _cachedMuscleBumpTex.wrapS = THREE.RepeatWrapping;
  _cachedMuscleBumpTex.wrapT = THREE.RepeatWrapping;
  return { albedo: _cachedMuscleAlbedoTex, bump: _cachedMuscleBumpTex };
}

// Sculpted fusiform muscle belly (tapered tendons at both ends + fuller muscle belly)
function createMuscleBellyGeometry(length = 0.5, maxR = 0.07, topR = 0.025, botR = 0.022, peakOffset = 0.56) {
  const pts = [];
  const steps = 18;
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const y = (t - 0.5) * length;
    const arch = Math.sin(Math.pow(t, 1.05 / Math.max(0.25, peakOffset)) * Math.PI);
    const endBlend = botR * (1 - t) + topR * t;
    const r = Math.max(0.002, endBlend * 0.45 + maxR * Math.pow(Math.max(0, arch), 0.78));
    pts.push(new THREE.Vector2(r, y));
  }
  return new THREE.LatheGeometry(pts, 20);
}

// Full-torso sculpted anatomical skin contour (chest flare, waist taper, pelvic hips)
function createTorsoSkinGeometry() {
  const profile = [
    [0.02, -0.96],
    [0.34, -0.82],
    [0.44, -0.58],
    [0.41, -0.30],
    [0.36, -0.02],
    [0.43, 0.34],
    [0.52, 0.68],
    [0.48, 0.88],
    [0.24, 1.00],
    [0.17, 1.15],
    [0.15, 1.32]
  ];
  const pts = profile.map(([r, y]) => new THREE.Vector2(r, y));
  return new THREE.LatheGeometry(pts, 32);
}

// Smooth tapered dermal limb sleeve
function createLimbSkinGeometry(length = 0.6, rTop = 0.11, rMid = 0.095, rBot = 0.075) {
  const pts = [
    new THREE.Vector2(0.002, -length / 2),
    new THREE.Vector2(rBot, -length * 0.45),
    new THREE.Vector2(rMid, 0),
    new THREE.Vector2(rTop, length * 0.44),
    new THREE.Vector2(0.002, length / 2)
  ];
  return new THREE.LatheGeometry(pts, 20);
}
import {
  RotateCw, ZoomIn, ZoomOut, Eye, RefreshCw, Info,
  Layers, Activity, AlertTriangle, Volume2, VolumeX,
  Sparkles, CheckCircle2, ShieldAlert, Crosshair, MapPin,
  Stethoscope, ArrowRight, X, ChevronRight, HeartPulse
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { useNavigate } from 'react-router-dom';

// Procedural organic tissue bump texture for internal organs & vessels
let _cachedTissueBumpTex = null;
function getTissueBumpTexture() {
  if (_cachedTissueBumpTex) return _cachedTissueBumpTex;
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#808080';
  ctx.fillRect(0, 0, 128, 128);
  for (let i = 0; i < 420; i++) {
    const x = (i * 43) % 128;
    const y = (i * 61) % 128;
    const rx = 3 + (i % 7);
    const ry = 2 + (i % 5);
    const v = 100 + ((i * 23) % 55);
    ctx.strokeStyle = `rgb(${v},${v},${v})`;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, (i % 6) * 0.5, 0, Math.PI * 2);
    ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  _cachedTissueBumpTex = tex;
  return tex;
}

// Sculpted anatomical conical heart ventricular chamber (LatheGeometry)
function createConicalHeartGeometry() {
  const pts = [];
  const steps = 20;
  for (let i = 0; i <= steps; i++) {
    const t = i / steps; // 0 = cardiac apex (bottom), 1 = base (top)
    const y = (t - 0.5) * 0.62;
    const r = t < 0.05
      ? 0.045 * (t / 0.05)
      : Math.sin(Math.pow(t, 0.72) * Math.PI * 0.88) * 0.255;
    pts.push(new THREE.Vector2(Math.max(0.002, r), y));
  }
  return new THREE.LatheGeometry(pts, 28);
}

// Bean-shaped renal cortex ExtrudeGeometry
function createKidneyGeometry() {
  const shape = new THREE.Shape();
  shape.moveTo(-0.02, 0.16);
  shape.bezierCurveTo(0.14, 0.18, 0.15, -0.18, -0.02, -0.16);
  shape.bezierCurveTo(-0.09, -0.14, -0.05, -0.04, -0.03, 0);
  shape.bezierCurveTo(-0.05, 0.04, -0.09, 0.14, -0.02, 0.16);
  return new THREE.ExtrudeGeometry(shape, {
    depth: 0.075,
    bevelEnabled: true,
    bevelThickness: 0.038,
    bevelSize: 0.032,
    bevelSegments: 5,
    curveSegments: 20
  });
}

// Reusable pulsing beacon for highlighting active pathology on internal organs
function OrganPathologyBeacon({ position = [0, 0, 0.15], color = '#ef4444' }) {
  const ringRef = useRef();
  useFrame((state) => {
    if (ringRef.current) {
      const pulse = 1 + Math.sin(state.clock.elapsedTime * 5.0) * 0.16;
      ringRef.current.scale.set(pulse, pulse, pulse);
    }
  });

  return (
    <group position={position}>
      <pointLight distance={1.1} intensity={1.7} color={color} />
      <mesh ref={ringRef}>
        <torusGeometry args={[0.11, 0.015, 12, 28]} />
        <meshBasicMaterial color="#fbbf24" />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.045, 14, 14]} />
        <meshBasicMaterial color={color} />
      </mesh>
    </group>
  );
}

// ==============================================================================
// 1. PROCEDURAL 3D MESHES: BRAIN & NEUROLOGY (CONVOLUTED GYRI & CEREBELLUM)
// ==============================================================================
function BrainMesh({ isSelected, isHovered, onSelect, onHover, showPathology, language }) {
  const meshRef = useRef();
  const tissueBump = React.useMemo(() => getTissueBumpTexture(), []);

  useFrame((state, delta) => {
    if (isSelected && meshRef.current) {
      meshRef.current.rotation.y += delta * 0.15;
    }
  });

  const brainColor = showPathology ? '#be185d' : isSelected ? '#f43f5e' : isHovered ? '#fb7185' : '#f472b6';
  const brainEmissive = showPathology ? '#831843' : isSelected ? '#be123c' : isHovered ? '#fda4af' : '#701a75';
  const brainEmissiveInt = showPathology ? 0.65 : isSelected ? 0.55 : isHovered ? 0.35 : 0.12;

  return (
    <group
      ref={meshRef}
      position={[0, 1.93, -0.02]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect('brain');
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        onHover('brain');
      }}
      onPointerOut={() => onHover(null)}
    >
      {/* Left & Right Cerebral Hemispheres fitted inside the Cranial Vault */}
      {[-0.10, 0.10].map((hx, sideIdx) => (
        <group key={`hemi_${sideIdx}`} position={[hx, 0.01, 0]}>
          <mesh scale={[0.165, 0.24, 0.30]}>
            <sphereGeometry args={[1, 32, 32]} />
            <meshPhysicalMaterial
              color={brainColor}
              roughness={0.34}
              clearcoat={0.38}
              clearcoatRoughness={0.28}
              bumpMap={tissueBump}
              bumpScale={0.018}
              emissive={brainEmissive}
              emissiveIntensity={brainEmissiveInt}
            />
          </mesh>
          {/* Temporal Lobe lateral bulge */}
          <mesh position={[hx > 0 ? 0.035 : -0.035, -0.08, 0.04]} scale={[0.085, 0.085, 0.17]} rotation={[0.15, 0, 0]}>
            <capsuleGeometry args={[0.75, 0.85, 8, 16]} />
            <meshPhysicalMaterial color={brainColor} roughness={0.36} clearcoat={0.34} bumpMap={tissueBump} bumpScale={0.016} />
          </mesh>
          {/* Convoluted Cortical Gyri Loops */}
          {[
            { pos: [0, 0.10, 0.10], rot: [0.3, 0.2, 0.2], r: 0.115 },
            { pos: [0, 0.13, -0.02], rot: [0.1, -0.3, 0], r: 0.13 },
            { pos: [0, 0.09, -0.13], rot: [-0.3, 0.25, -0.2], r: 0.11 },
            { pos: [hx > 0 ? 0.045 : -0.045, 0.01, 0.03], rot: [0.4, 0.6, 0.4], r: 0.12 }
          ].map((g, gi) => (
            <mesh key={`gyr_${gi}`} position={g.pos} rotation={g.rot}>
              <torusGeometry args={[g.r, 0.022, 10, 22, Math.PI * 0.92]} />
              <meshPhysicalMaterial color="#db2777" roughness={0.35} clearcoat={0.3} />
            </mesh>
          ))}
        </group>
      ))}

      {/* Bilateral Cerebellum with Folia Ridges */}
      {[-0.085, 0.085].map((cx, ci) => (
        <mesh key={`cereb_${ci}`} position={[cx, -0.20, -0.13]} scale={[0.105, 0.095, 0.12]}>
          <sphereGeometry args={[1, 20, 20]} />
          <meshPhysicalMaterial color="#be185d" roughness={0.44} clearcoat={0.22} bumpMap={tissueBump} bumpScale={0.022} />
        </mesh>
      ))}
      {/* Pons & Brainstem */}
      <mesh position={[0, -0.25, -0.03]} scale={[0.075, 0.075, 0.075]}>
        <sphereGeometry args={[1, 18, 18]} />
        <meshPhysicalMaterial color="#9d174d" roughness={0.38} clearcoat={0.25} />
      </mesh>
      <mesh position={[0, -0.45, -0.05]} scale={[0.068, 0.22, 0.068]}>
        <capsuleGeometry args={[0.9, 1.4, 8, 16]} />
        <meshPhysicalMaterial color="#9d174d" roughness={0.38} />
      </mesh>

      {/* Pathology Indicator Ring */}
      {showPathology && (
        <mesh position={[0.2, 0.1, 0.2]}>
          <ringGeometry args={[0.08, 0.14, 24]} />
          <meshBasicMaterial color="#ef4444" side={THREE.DoubleSide} />
        </mesh>
      )}
    </group>
  );
}

// ==============================================================================
// 2. PROCEDURAL 3D MESHES: CARDIOVASCULAR HEART (CONICAL APEX, CORONARIES, GREAT VESSELS)
// ==============================================================================
function HeartMesh({ isSelected, isHovered, onSelect, onHover, showPathology, language, pathologyData }) {
  const heartGroupRef = useRef();
  const ringRef = useRef();
  const tissueBump = React.useMemo(() => getTissueBumpTexture(), []);
  const heartGeo = React.useMemo(() => createConicalHeartGeometry(), []);
  const ladCurve = React.useMemo(() => new THREE.CatmullRomCurve3([
    new THREE.Vector3(-0.02, 0.16, 0.21),
    new THREE.Vector3(0.03, 0.04, 0.24),
    new THREE.Vector3(0.06, -0.10, 0.20),
    new THREE.Vector3(0.08, -0.22, 0.12)
  ]), []);
  const circumflexCurve = React.useMemo(() => new THREE.CatmullRomCurve3([
    new THREE.Vector3(-0.02, 0.16, 0.21),
    new THREE.Vector3(0.14, 0.12, 0.16),
    new THREE.Vector3(0.22, 0.02, 0.02)
  ]), []);

  useFrame((state) => {
    if (heartGroupRef.current) {
      const beatRate = showPathology ? 4.8 : 3.0;
      const s = 1 + Math.sin(state.clock.elapsedTime * beatRate) * (showPathology ? 0.055 : 0.04);
      heartGroupRef.current.scale.set(s, s, s);
    }
    if (ringRef.current && showPathology) {
      const pulse = 1 + Math.sin(state.clock.elapsedTime * 5.0) * 0.14;
      ringRef.current.scale.set(pulse, pulse, pulse);
    }
  });

  const issueCount = Array.isArray(pathologyData?.parameters)
    ? pathologyData.parameters.filter(p => p.status !== 'Normal').length
    : 0;

  return (
    <group
      ref={heartGroupRef}
      position={[0.08, 0.75, 0.12]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect('heart');
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        onHover('heart');
      }}
      onPointerOut={() => onHover(null)}
    >
      {/* Sculpted Conical Ventricular Myocardium */}
      <mesh geometry={heartGeo} rotation={[0.12, -0.15, -0.28]}>
        <meshPhysicalMaterial
          color={showPathology ? '#dc2626' : isSelected ? '#dc2626' : isHovered ? '#ef4444' : '#be123c'}
          roughness={0.28}
          clearcoat={0.45}
          clearcoatRoughness={0.22}
          bumpMap={tissueBump}
          bumpScale={0.014}
          emissive={showPathology ? '#ef4444' : isSelected ? '#991b1b' : isHovered ? '#f87171' : '#881337'}
          emissiveIntensity={showPathology ? 0.85 : isSelected ? 0.55 : isHovered ? 0.35 : 0.14}
        />
      </mesh>
      {/* Right & Left Atrial Auricles */}
      <mesh position={[-0.13, 0.20, 0.03]} scale={[0.10, 0.11, 0.10]}>
        <sphereGeometry args={[1, 18, 18]} />
        <meshPhysicalMaterial color="#9f1239" roughness={0.32} clearcoat={0.4} />
      </mesh>
      <mesh position={[0.11, 0.18, 0.04]} scale={[0.095, 0.10, 0.095]}>
        <sphereGeometry args={[1, 18, 18]} />
        <meshPhysicalMaterial color="#9f1239" roughness={0.32} clearcoat={0.4} />
      </mesh>

      {/* Aortic Arch + Ascending Carotid/Subclavian Trunks */}
      <mesh position={[0.02, 0.34, -0.04]} rotation={[0.35, 0.2, -0.35]}>
        <torusGeometry args={[0.14, 0.048, 16, 28, Math.PI * 0.95]} />
        <meshPhysicalMaterial color="#dc2626" roughness={0.28} clearcoat={0.38} />
      </mesh>
      {[-0.04, 0.01, 0.06].map((ax, ai) => (
        <mesh key={`arch_br_${ai}`} position={[ax, 0.49, -0.04]} rotation={[0, 0, ai * -0.12]} scale={[0.016, 0.08, 0.016]}>
          <cylinderGeometry args={[0.9, 1, 1, 12]} />
          <meshPhysicalMaterial color="#dc2626" roughness={0.3} clearcoat={0.35} />
        </mesh>
      ))}

      {/* Pulmonary Trunk & Bifurcation */}
      <mesh position={[-0.08, 0.26, 0.08]} rotation={[-0.2, 0, 0.32]} scale={[0.042, 0.19, 0.042]}>
        <cylinderGeometry args={[1, 1, 1, 16]} />
        <meshPhysicalMaterial color="#2563eb" roughness={0.3} clearcoat={0.35} />
      </mesh>

      {/* Superior & Inferior Vena Cava */}
      <mesh position={[0.14, 0.30, -0.06]} scale={[0.038, 0.22, 0.038]}>
        <cylinderGeometry args={[1, 1, 1, 16]} />
        <meshPhysicalMaterial color="#1d4ed8" roughness={0.3} clearcoat={0.35} />
      </mesh>

      {/* Left Anterior Descending & Circumflex Coronary Arteries */}
      <mesh>
        <tubeGeometry args={[ladCurve, 18, 0.012, 8, false]} />
        <meshPhysicalMaterial color={showPathology ? '#fbbf24' : '#ef4444'} emissive={showPathology ? '#f59e0b' : '#7f1d1d'} emissiveIntensity={showPathology ? 0.9 : 0.2} clearcoat={0.4} />
      </mesh>
      <mesh>
        <tubeGeometry args={[circumflexCurve, 14, 0.010, 8, false]} />
        <meshPhysicalMaterial color={showPathology ? '#fbbf24' : '#ef4444'} emissive={showPathology ? '#f59e0b' : '#7f1d1d'} emissiveIntensity={showPathology ? 0.85 : 0.2} clearcoat={0.4} />
      </mesh>

      {/* Pathology Hotspot Ring when Heart has active problem */}
      {showPathology && (
        <group position={[0.02, 0.02, 0.25]}>
          <pointLight distance={1.0} intensity={1.6} color="#ef4444" />
          <mesh ref={ringRef}>
            <ringGeometry args={[0.09, 0.14, 32]} />
            <meshBasicMaterial color="#fbbf24" side={THREE.DoubleSide} transparent opacity={0.95} />
          </mesh>
          <mesh>
            <sphereGeometry args={[0.045, 16, 16]} />
            <meshBasicMaterial color="#ef4444" />
          </mesh>
        </group>
      )}
    </group>
  );
}

// ==============================================================================
// 3. PROCEDURAL 3D MESHES: RESPIRATORY LUNGS (SEGMENTED LOBES + BRONCHIAL TREE)
// ==============================================================================
function LungsMesh({ isSelected, isHovered, onSelect, onHover, showPathology, dimmed = false }) {
  const lungsRef = useRef();
  const tissueBump = React.useMemo(() => getTissueBumpTexture(), []);

  useFrame((state) => {
    if (lungsRef.current) {
      const breath = 1 + Math.sin(state.clock.elapsedTime * 1.5) * 0.024;
      lungsRef.current.scale.set(breath, breath, breath);
    }
  });

  const lungColor = showPathology ? '#0284c7' : isSelected ? '#0ea5e9' : isHovered ? '#38bdf8' : '#f4a29e';
  const lungEmissive = showPathology ? '#0369a1' : isSelected ? '#0284c7' : isHovered ? '#38bdf8' : '#7f1d1d';
  const lungEmissiveInt = showPathology ? 0.65 : isSelected ? 0.5 : isHovered ? 0.35 : 0.10;
  const lungOpacity = dimmed ? 0.16 : 0.86;
  const airwayOpacity = dimmed ? 0.16 : 1.0;

  return (
    <group
      ref={lungsRef}
      position={[0, 0.72, 0]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect('lungs');
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        onHover('lungs');
      }}
      onPointerOut={() => onHover(null)}
    >
      {/* Cartilaginous Trachea Windpipe with C-Rings */}
      <group position={[0, 0.52, 0.02]}>
        <mesh scale={[0.042, 0.44, 0.042]}>
          <cylinderGeometry args={[1, 1, 1, 16]} />
          <meshPhysicalMaterial color="#cbd5e1" roughness={0.38} clearcoat={0.2} transparent opacity={airwayOpacity} depthWrite={!dimmed} />
        </mesh>
        {[-0.16, -0.10, -0.04, 0.02, 0.08, 0.14].map((ry, ri) => (
          <mesh key={`tring_${ri}`} position={[0, ry, 0]} rotation={[Math.PI / 2, 0, 0]}>
            <torusGeometry args={[0.044, 0.008, 8, 16]} />
            <meshStandardMaterial color="#e2e8f0" roughness={0.35} transparent opacity={airwayOpacity} depthWrite={!dimmed} />
          </mesh>
        ))}
        {/* Bifurcating Primary Mainstem Bronchi */}
        {[-1, 1].map((side, bi) => (
          <mesh key={`bron_${bi}`} position={[side * 0.12, -0.26, 0]} rotation={[0, 0, side * 0.85]} scale={[0.028, 0.24, 0.028]}>
            <cylinderGeometry args={[1, 0.85, 1, 12]} />
            <meshStandardMaterial color="#cbd5e1" roughness={0.38} transparent opacity={airwayOpacity} depthWrite={!dimmed} />
          </mesh>
        ))}
      </group>

      {/* Right Lung (Superior, Middle & Inferior Anatomical Lobes) */}
      <group position={[0.35, 0, 0]}>
        <mesh position={[-0.02, 0.15, 0]} scale={[0.20, 0.23, 0.22]} rotation={[0, 0, 0.18]}>
          <sphereGeometry args={[1, 24, 24]} />
          <meshPhysicalMaterial color={lungColor} roughness={0.36} clearcoat={0.32} bumpMap={tissueBump} bumpScale={0.015} transparent opacity={lungOpacity} depthWrite={!dimmed} emissive={lungEmissive} emissiveIntensity={lungEmissiveInt} />
        </mesh>
        <mesh position={[0.02, -0.04, 0.02]} scale={[0.24, 0.21, 0.25]}>
          <sphereGeometry args={[1, 24, 24]} />
          <meshPhysicalMaterial color={lungColor} roughness={0.36} clearcoat={0.32} bumpMap={tissueBump} bumpScale={0.015} transparent opacity={lungOpacity} depthWrite={!dimmed} emissive={lungEmissive} emissiveIntensity={lungEmissiveInt} />
        </mesh>
        <mesh position={[0.03, -0.22, -0.01]} scale={[0.25, 0.18, 0.26]} rotation={[0.08, 0, -0.08]}>
          <sphereGeometry args={[1, 24, 24]} />
          <meshPhysicalMaterial color={lungColor} roughness={0.36} clearcoat={0.32} bumpMap={tissueBump} bumpScale={0.015} transparent opacity={lungOpacity} depthWrite={!dimmed} emissive={lungEmissive} emissiveIntensity={lungEmissiveInt} />
        </mesh>
        {showPathology && <OrganPathologyBeacon position={[0.05, -0.20, 0.18]} color="#f59e0b" />}
      </group>

      {/* Left Lung (Superior & Inferior Lobes with Cardiac Notch) */}
      <group position={[-0.33, 0, 0]}>
        <mesh position={[0.02, 0.14, 0]} scale={[0.19, 0.23, 0.21]} rotation={[0, 0, -0.18]}>
          <sphereGeometry args={[1, 24, 24]} />
          <meshPhysicalMaterial color={lungColor} roughness={0.36} clearcoat={0.32} bumpMap={tissueBump} bumpScale={0.015} transparent opacity={lungOpacity} depthWrite={!dimmed} emissive={lungEmissive} emissiveIntensity={lungEmissiveInt} />
        </mesh>
        <mesh position={[-0.03, -0.15, 0]} scale={[0.23, 0.25, 0.24]} rotation={[0.08, 0, 0.08]}>
          <sphereGeometry args={[1, 24, 24]} />
          <meshPhysicalMaterial color={lungColor} roughness={0.36} clearcoat={0.32} bumpMap={tissueBump} bumpScale={0.015} transparent opacity={lungOpacity} depthWrite={!dimmed} emissive={lungEmissive} emissiveIntensity={lungEmissiveInt} />
        </mesh>
      </group>
    </group>
  );
}

// ==============================================================================
// 4. PROCEDURAL 3D MESHES: HEPATIC LIVER & GALLBLADDER
// ==============================================================================
function LiverMesh({ isSelected, isHovered, onSelect, onHover, showPathology, dimmed = false }) {
  const tissueBump = React.useMemo(() => getTissueBumpTexture(), []);
  const liverColor = showPathology ? '#d97706' : isSelected ? '#b45309' : isHovered ? '#d97706' : '#883c1c';
  const liverEmissive = showPathology ? '#b45309' : isSelected ? '#b45309' : isHovered ? '#f59e0b' : '#451a03';
  const liverInt = showPathology ? 0.65 : isSelected ? 0.55 : isHovered ? 0.35 : 0.12;
  const organOpacity = dimmed ? 0.16 : 0.96;

  return (
    <group
      position={[0.20, 0.38, 0.14]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect('liver');
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        onHover('liver');
      }}
      onPointerOut={() => onHover(null)}
    >
      {/* Large Right Hepatic Lobe */}
      <mesh position={[0.10, 0.02, 0]} scale={[0.28, 0.22, 0.23]} rotation={[0.1, -0.18, -0.22]}>
        <sphereGeometry args={[1, 28, 24]} />
        <meshPhysicalMaterial color={liverColor} roughness={0.28} clearcoat={0.48} clearcoatRoughness={0.22} bumpMap={tissueBump} bumpScale={0.01} emissive={liverEmissive} emissiveIntensity={liverInt} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      {/* Tapered Left Hepatic Lobe */}
      <mesh position={[-0.14, 0.08, 0.04]} scale={[0.20, 0.13, 0.16]} rotation={[0.05, 0.2, 0.25]}>
        <sphereGeometry args={[1, 24, 20]} />
        <meshPhysicalMaterial color={liverColor} roughness={0.28} clearcoat={0.48} clearcoatRoughness={0.22} bumpMap={tissueBump} bumpScale={0.01} emissive={liverEmissive} emissiveIntensity={liverInt} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      {/* Falciform Ligament Division */}
      <mesh position={[-0.02, 0.05, 0.16]} scale={[0.015, 0.15, 0.06]} rotation={[0.1, 0, -0.15]}>
        <capsuleGeometry args={[0.7, 0.9, 4, 8]} />
        <meshStandardMaterial color="#fef3c7" roughness={0.5} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      {/* Gallbladder & Cystic Bile Duct */}
      <mesh position={[0.03, -0.14, 0.11]} scale={[0.058, 0.105, 0.058]} rotation={[0.25, 0, -0.25]}>
        <capsuleGeometry args={[0.8, 0.9, 8, 16]} />
        <meshPhysicalMaterial color={showPathology ? '#65a30d' : '#4d7c0f'} roughness={0.26} clearcoat={0.5} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      <mesh position={[-0.01, -0.07, 0.08]} rotation={[0, 0, 0.4]} scale={[0.012, 0.09, 0.012]}>
        <cylinderGeometry args={[1, 1, 1, 8]} />
        <meshStandardMaterial color="#84cc16" roughness={0.35} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      {showPathology && <OrganPathologyBeacon position={[0.08, 0.02, 0.25]} color="#f59e0b" />}
    </group>
  );
}

// ==============================================================================
// 5. PROCEDURAL 3D MESHES: J-SHAPED GASTRIC STOMACH & DUODENAL LOOP
// ==============================================================================
function StomachMesh({ isSelected, isHovered, onSelect, onHover, showPathology, dimmed = false }) {
  const tissueBump = React.useMemo(() => getTissueBumpTexture(), []);
  const stomachCurve = React.useMemo(() => new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.05, 0.25, -0.02),
    new THREE.Vector3(-0.08, 0.14, 0.03),
    new THREE.Vector3(-0.10, -0.04, 0.06),
    new THREE.Vector3(0.02, -0.14, 0.05),
    new THREE.Vector3(0.16, -0.10, 0.02)
  ]), []);

  const stomachColor = showPathology ? '#059669' : isSelected ? '#10b981' : isHovered ? '#34d399' : '#e07a5f';
  const stomachEmissive = showPathology ? '#047857' : isSelected ? '#059669' : isHovered ? '#6ee7b7' : '#7c2d12';
  const stomachInt = showPathology ? 0.6 : isSelected ? 0.5 : isHovered ? 0.35 : 0.10;
  const organOpacity = dimmed ? 0.16 : 0.96;

  return (
    <group
      position={[-0.18, 0.36, 0.16]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect('stomach');
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        onHover('stomach');
      }}
      onPointerOut={() => onHover(null)}
    >
      {/* J-Shaped Muscular Stomach Tube + Fundus */}
      <mesh>
        <tubeGeometry args={[stomachCurve, 26, 0.115, 16, false]} />
        <meshPhysicalMaterial color={stomachColor} roughness={0.32} clearcoat={0.38} bumpMap={tissueBump} bumpScale={0.016} emissive={stomachEmissive} emissiveIntensity={stomachInt} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      <mesh position={[-0.08, 0.16, 0.02]} scale={[0.14, 0.14, 0.13]}>
        <sphereGeometry args={[1, 20, 20]} />
        <meshPhysicalMaterial color={stomachColor} roughness={0.32} clearcoat={0.38} bumpMap={tissueBump} bumpScale={0.016} emissive={stomachEmissive} emissiveIntensity={stomachInt} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      {/* Esophageal Cardia Inlet */}
      <mesh position={[0.05, 0.34, -0.02]} scale={[0.036, 0.18, 0.036]}>
        <cylinderGeometry args={[1, 1, 1, 12]} />
        <meshPhysicalMaterial color={stomachColor} roughness={0.36} clearcoat={0.3} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      {showPathology && <OrganPathologyBeacon position={[-0.04, 0.04, 0.18]} color="#10b981" />}
    </group>
  );
}

// ==============================================================================
// 6. PROCEDURAL 3D MESHES: PANCREAS (ACINAR LOBULES & DUCT)
// ==============================================================================
function PancreasMesh({ isSelected, isHovered, onSelect, onHover, showPathology, dimmed = false }) {
  const tissueBump = React.useMemo(() => getTissueBumpTexture(), []);
  const pColor = showPathology ? '#f59e0b' : isSelected ? '#fbbf24' : isHovered ? '#fde68a' : '#eab308';
  const pEmissive = showPathology ? '#d97706' : isSelected ? '#b45309' : isHovered ? '#fbbf24' : '#78350f';
  const pInt = showPathology ? 0.85 : isSelected ? 0.55 : isHovered ? 0.3 : 0.10;
  const organOpacity = dimmed ? 0.16 : 0.98;

  return (
    <group
      position={[0.02, 0.24, 0.08]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect('pancreas');
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        onHover('pancreas');
      }}
      onPointerOut={() => onHover(null)}
    >
      {/* Head, Neck, Body & Tail Lobular Clusters */}
      {[
        { pos: [0.16, -0.04, 0], scale: [0.09, 0.085, 0.08] },
        { pos: [0.05, -0.01, 0.01], scale: [0.10, 0.072, 0.075] },
        { pos: [-0.07, 0.02, 0], scale: [0.10, 0.065, 0.07] },
        { pos: [-0.18, 0.05, -0.02], scale: [0.085, 0.05, 0.055] }
      ].map((lob, li) => (
        <mesh key={`plob_${li}`} position={lob.pos} scale={lob.scale}>
          <sphereGeometry args={[1, 18, 18]} />
          <meshPhysicalMaterial color={pColor} roughness={0.38} clearcoat={0.28} bumpMap={tissueBump} bumpScale={0.022} emissive={pEmissive} emissiveIntensity={pInt} transparent opacity={organOpacity} depthWrite={!dimmed} />
        </mesh>
      ))}
      <mesh position={[0, 0, 0.055]} scale={[0.28, 0.012, 0.012]} rotation={[0, 0, -0.18]}>
        <cylinderGeometry args={[1, 1, 1, 8]} />
        <meshStandardMaterial color="#fef9c3" opacity={dimmed ? 0.14 : 0.85} transparent depthWrite={!dimmed} />
      </mesh>
      {showPathology && <OrganPathologyBeacon position={[0.05, -0.01, 0.13]} color="#f59e0b" />}
    </group>
  );
}

// ==============================================================================
// 7. PROCEDURAL 3D MESHES: RENIFORM KIDNEYS, ADRENAL GLANDS & URETERS
// ==============================================================================
function KidneysMesh({ isSelected, isHovered, onSelect, onHover, showPathology, dimmed = false }) {
  const kidneyGeo = React.useMemo(() => createKidneyGeometry(), []);
  const tissueBump = React.useMemo(() => getTissueBumpTexture(), []);
  const kColor = showPathology ? '#9333ea' : isSelected ? '#a855f7' : isHovered ? '#c084fc' : '#7e22ce';
  const kEmissive = showPathology ? '#7e22ce' : isSelected ? '#7e22ce' : isHovered ? '#e9d5ff' : '#4c1d95';
  const kInt = showPathology ? 0.75 : isSelected ? 0.55 : isHovered ? 0.35 : 0.12;
  const organOpacity = dimmed ? 0.16 : 0.98;

  return (
    <group
      position={[0, 0.22, -0.14]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect('kidneys');
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        onHover('kidneys');
      }}
      onPointerOut={() => onHover(null)}
    >
      {/* Left Kidney (Bean Extrusion) + Adrenal Gland */}
      <group position={[-0.28, 0.02, -0.02]} rotation={[0, 0.22, 0.12]}>
        <mesh geometry={kidneyGeo} position={[0, 0, -0.038]} scale={[-1, 1, 1]}>
          <meshPhysicalMaterial color={kColor} roughness={0.28} clearcoat={0.45} bumpMap={tissueBump} bumpScale={0.012} emissive={kEmissive} emissiveIntensity={kInt} transparent opacity={organOpacity} depthWrite={!dimmed} />
        </mesh>
        <mesh position={[0.02, 0.21, 0]} scale={[0.06, 0.04, 0.05]}>
          <coneGeometry args={[1, 1.3, 6]} />
          <meshStandardMaterial color="#f59e0b" roughness={0.4} transparent opacity={organOpacity} depthWrite={!dimmed} />
        </mesh>
      </group>

      {/* Right Kidney (Slightly lower below liver) + Adrenal Gland */}
      <group position={[0.28, -0.04, -0.02]} rotation={[0, -0.22, -0.12]}>
        <mesh geometry={kidneyGeo} position={[0, 0, -0.038]}>
          <meshPhysicalMaterial color={kColor} roughness={0.28} clearcoat={0.45} bumpMap={tissueBump} bumpScale={0.012} emissive={kEmissive} emissiveIntensity={kInt} transparent opacity={organOpacity} depthWrite={!dimmed} />
        </mesh>
        <mesh position={[-0.02, 0.21, 0]} scale={[0.06, 0.04, 0.05]}>
          <coneGeometry args={[1, 1.3, 6]} />
          <meshStandardMaterial color="#f59e0b" roughness={0.4} transparent opacity={organOpacity} depthWrite={!dimmed} />
        </mesh>
      </group>

      {/* Ureters Descending to Pelvic Bladder */}
      {[-0.22, 0.22].map((x, i) => (
        <mesh key={i} position={[x, -0.30, 0.03]} rotation={[0, 0, x > 0 ? 0.15 : -0.15]} scale={[0.016, 0.54, 0.016]}>
          <cylinderGeometry args={[1, 0.85, 1, 12]} />
          <meshPhysicalMaterial color="#cbd5e1" roughness={0.35} clearcoat={0.25} transparent opacity={organOpacity} depthWrite={!dimmed} />
        </mesh>
      ))}
      {showPathology && <OrganPathologyBeacon position={[0.26, 0.0, -0.10]} color="#a855f7" />}
    </group>
  );
}

// ==============================================================================
// 8. PROCEDURAL 3D MESHES: COLON HAUSTRA & COILED SMALL INTESTINE
// ==============================================================================
function IntestinesMesh({ isSelected, isHovered, onSelect, onHover, showPathology, dimmed = false }) {
  const tissueBump = React.useMemo(() => getTissueBumpTexture(), []);
  const smallIntestineCurve = React.useMemo(() => new THREE.CatmullRomCurve3([
    new THREE.Vector3(-0.14, 0.08, 0.02),
    new THREE.Vector3(0.14, 0.06, 0.05),
    new THREE.Vector3(-0.15, 0.00, 0.07),
    new THREE.Vector3(0.15, -0.04, 0.04),
    new THREE.Vector3(-0.12, -0.10, 0.06),
    new THREE.Vector3(0.13, -0.15, 0.03),
    new THREE.Vector3(-0.08, -0.21, 0.02),
    new THREE.Vector3(0.12, -0.24, 0.0)
  ]), []);
  const colonCurve = React.useMemo(() => new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.28, -0.26, 0.02),
    new THREE.Vector3(0.30, -0.02, 0.03),
    new THREE.Vector3(0.26, 0.16, 0.05),
    new THREE.Vector3(0.0, 0.19, 0.07),
    new THREE.Vector3(-0.26, 0.16, 0.05),
    new THREE.Vector3(-0.30, -0.04, 0.03),
    new THREE.Vector3(-0.26, -0.26, 0.01),
    new THREE.Vector3(-0.12, -0.34, -0.02)
  ]), []);

  const gutColor = showPathology ? '#ea580c' : isSelected ? '#f97316' : isHovered ? '#fdba74' : '#f4a261';
  const gutEmissive = showPathology ? '#c2410c' : isSelected ? '#ea580c' : '#7c2d12';
  const gutInt = showPathology ? 0.65 : isSelected ? 0.45 : 0.10;
  const organOpacity = dimmed ? 0.16 : 0.96;

  return (
    <group
      position={[0, -0.14, 0.12]}
      onClick={(e) => {
        e.stopPropagation();
        onSelect('intestines');
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        onHover('intestines');
      }}
      onPointerOut={() => onHover(null)}
    >
      {/* Coiled Jejunum & Ileum Small Bowel */}
      <mesh>
        <tubeGeometry args={[smallIntestineCurve, 48, 0.046, 12, false]} />
        <meshPhysicalMaterial color={gutColor} roughness={0.34} clearcoat={0.35} bumpMap={tissueBump} bumpScale={0.014} emissive={gutEmissive} emissiveIntensity={gutInt} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      {/* Large Colon Frame (Ascending, Transverse, Descending, Sigmoid) */}
      <mesh>
        <tubeGeometry args={[colonCurve, 44, 0.068, 14, false]} />
        <meshPhysicalMaterial color="#ea580c" roughness={0.32} clearcoat={0.36} bumpMap={tissueBump} bumpScale={0.018} emissive={gutEmissive} emissiveIntensity={gutInt * 0.8} transparent opacity={organOpacity} depthWrite={!dimmed} />
      </mesh>
      {/* Vermiform Appendix (Right Lower Quadrant) */}
      <mesh position={[0.31, -0.34, 0.05]} scale={[0.022, 0.09, 0.022]} rotation={[0.3, 0, 0.4]}>
        <capsuleGeometry args={[0.8, 1, 6, 10]} />
        <meshPhysicalMaterial
          color={showPathology ? '#ef4444' : '#ea580c'}
          emissive={showPathology ? '#dc2626' : '#000000'}
          emissiveIntensity={showPathology ? 0.9 : 0}
          clearcoat={0.35}
          transparent
          opacity={organOpacity}
          depthWrite={!dimmed}
        />
      </mesh>
      {showPathology && <OrganPathologyBeacon position={[0.28, -0.28, 0.12]} color="#ef4444" />}
    </group>
  );
}

// ==============================================================================
// 8B. PROCEDURAL 3D MESHES: SYSTEMIC BLOOD VESSELS (ARTERIAL & VENOUS NETWORK)
// ==============================================================================
function VascularNetworkMesh({ visible = true }) {
  const arterialMatRef = useRef();

  const vascularCurves = React.useMemo(() => {
    const mk = (pts) => new THREE.CatmullRomCurve3(pts.map(([x, y, z]) => new THREE.Vector3(x, y, z)));
    return {
      // Major Arterial Trees (Crimson)
      aortaTrunk: mk([[0.05, 0.98, 0.05], [0.02, 0.82, -0.04], [0.0, 0.45, -0.08], [0.0, -0.05, -0.06]]),
      carotidRight: mk([[0.02, 1.15, 0.02], [-0.07, 1.45, 0.01], [-0.08, 1.76, 0.0]]),
      carotidLeft: mk([[0.05, 1.15, 0.02], [0.08, 1.45, 0.01], [0.08, 1.76, 0.0]]),
      subclavianArmRight: mk([[0.02, 1.15, 0.02], [-0.45, 1.14, 0.02], [-0.80, 0.98, 0.02], [-0.82, 0.45, 0.02], [-0.82, 0.04, 0.02]]),
      subclavianArmLeft: mk([[0.05, 1.15, 0.02], [0.45, 1.14, 0.02], [0.80, 0.98, 0.02], [0.82, 0.45, 0.02], [0.82, 0.04, 0.02]]),
      iliacFemoralRight: mk([[0.0, -0.05, -0.06], [-0.20, -0.35, -0.02], [-0.24, -0.82, 0.03], [-0.26, -1.45, 0.01], [-0.26, -1.96, 0.03]]),
      iliacFemoralLeft: mk([[0.0, -0.05, -0.06], [0.20, -0.35, -0.02], [0.24, -0.82, 0.03], [0.26, -1.45, 0.01], [0.26, -1.96, 0.03]]),
      renalArteryRight: mk([[0.0, 0.22, -0.08], [-0.26, 0.24, -0.14]]),
      renalArteryLeft: mk([[0.0, 0.22, -0.08], [0.26, 0.18, -0.14]]),

      // Major Venous Return Trees (Royal Blue)
      venaCavaTrunk: mk([[0.12, 1.05, -0.01], [0.07, 0.65, -0.04], [0.05, 0.25, -0.05], [0.04, -0.08, -0.04]]),
      jugularRight: mk([[-0.11, 1.76, -0.01], [-0.10, 1.45, 0.0], [0.06, 1.15, -0.01]]),
      jugularLeft: mk([[0.11, 1.76, -0.01], [0.11, 1.45, 0.0], [0.10, 1.15, -0.01]]),
      veinArmRight: mk([[-0.84, 0.04, -0.01], [-0.84, 0.55, 0.0], [-0.76, 1.05, 0.0], [-0.42, 1.12, 0.0], [0.06, 1.12, -0.01]]),
      veinArmLeft: mk([[0.84, 0.04, -0.01], [0.84, 0.55, 0.0], [0.76, 1.05, 0.0], [0.42, 1.12, 0.0], [0.10, 1.12, -0.01]]),
      veinLegRight: mk([[-0.29, -1.94, 0.02], [-0.28, -1.35, 0.02], [-0.22, -0.75, 0.03], [-0.16, -0.35, -0.01], [0.04, -0.08, -0.04]]),
      veinLegLeft: mk([[0.29, -1.94, 0.02], [0.28, -1.35, 0.02], [0.22, -0.75, 0.03], [0.16, -0.35, -0.01], [0.04, -0.08, -0.04]])
    };
  }, []);

  useFrame((state) => {
    if (arterialMatRef.current) {
      arterialMatRef.current.emissiveIntensity = 0.25 + Math.max(0, Math.sin(state.clock.elapsedTime * 4.2)) * 0.25;
    }
  });

  if (!visible) return null;

  return (
    <group raycast={() => null}>
      {/* Arterial Network */}
      {[
        { curve: vascularCurves.aortaTrunk, r: 0.028 },
        { curve: vascularCurves.carotidRight, r: 0.013 },
        { curve: vascularCurves.carotidLeft, r: 0.013 },
        { curve: vascularCurves.subclavianArmRight, r: 0.012 },
        { curve: vascularCurves.subclavianArmLeft, r: 0.012 },
        { curve: vascularCurves.iliacFemoralRight, r: 0.016 },
        { curve: vascularCurves.iliacFemoralLeft, r: 0.016 },
        { curve: vascularCurves.renalArteryRight, r: 0.012 },
        { curve: vascularCurves.renalArteryLeft, r: 0.012 }
      ].map((v, idx) => (
        <mesh key={`art_${idx}`} raycast={() => null}>
          <tubeGeometry args={[v.curve, 24, v.r, 8, false]} />
          <meshPhysicalMaterial
            ref={idx === 0 ? arterialMatRef : undefined}
            color="#dc2626"
            emissive="#991b1b"
            emissiveIntensity={0.28}
            roughness={0.28}
            clearcoat={0.45}
            transparent
            opacity={0.86}
          />
        </mesh>
      ))}

      {/* Venous Network */}
      {[
        { curve: vascularCurves.venaCavaTrunk, r: 0.026 },
        { curve: vascularCurves.jugularRight, r: 0.012 },
        { curve: vascularCurves.jugularLeft, r: 0.012 },
        { curve: vascularCurves.veinArmRight, r: 0.010 },
        { curve: vascularCurves.veinArmLeft, r: 0.010 },
        { curve: vascularCurves.veinLegRight, r: 0.014 },
        { curve: vascularCurves.veinLegLeft, r: 0.014 }
      ].map((v, idx) => (
        <mesh key={`vein_${idx}`} raycast={() => null}>
          <tubeGeometry args={[v.curve, 24, v.r, 8, false]} />
          <meshPhysicalMaterial
            color="#2563eb"
            emissive="#1e3a8a"
            emissiveIntensity={0.18}
            roughness={0.3}
            clearcoat={0.4}
            transparent
            opacity={0.82}
          />
        </mesh>
      ))}
    </group>
  );
}

// ==============================================================================
// 9. PROCEDURAL 3D MESHES: REALISTIC SKELETON & ANATOMICAL BONES
// ==============================================================================
function BoneFractureMarker({ position = [0, 0, 0.05], label = 'Fracture Localized' }) {
  const haloRef = useRef();
  useFrame((state) => {
    if (haloRef.current) {
      const pulse = 1 + Math.sin(state.clock.elapsedTime * 5.2) * 0.14;
      haloRef.current.scale.set(pulse, pulse, pulse);
    }
  });

  return (
    <group position={position}>
      <pointLight distance={1.1} intensity={1.9} color="#ef4444" />
      <mesh ref={haloRef}>
        <torusGeometry args={[0.105, 0.014, 14, 28]} />
        <meshStandardMaterial color="#f87171" emissive="#dc2626" emissiveIntensity={1.4} />
      </mesh>
      {/* Cortical Fracture Hairline Crack */}
      <mesh rotation={[0, 0, 0.55]} scale={[0.095, 0.012, 0.024]}>
        <boxGeometry args={[1, 1, 1]} />
        <meshBasicMaterial color="#ffffff" />
      </mesh>
      <mesh rotation={[0, 0, -0.45]} position={[0.015, -0.01, 0]} scale={[0.065, 0.010, 0.024]}>
        <boxGeometry args={[1, 1, 1]} />
        <meshBasicMaterial color="#fecaca" />
      </mesh>
      <mesh position={[0, 0, 0]}>
        <sphereGeometry args={[0.028, 12, 12]} />
        <meshBasicMaterial color="#ef4444" />
      </mesh>
    </group>
  );
}

function SkeletalMesh({ visible = true, isSelected, showPathology, onSelect, onSelectBonePart, xrayMode = false, targetBonePart = 'general', isLeftSide = false }) {
  const boneBumpMap = React.useMemo(() => getBoneBumpTexture(), []);
  const boneAlbedoMap = React.useMemo(() => getBoneAlbedoTexture(), []);
  const boneGeoms = React.useMemo(() => {
    const ribSpecs = [
      { y: 1.32, w: 0.34, db: 0.16, df: 0.18, droop: 0.11, reach: 0.90, r: 0.015 },
      { y: 1.25, w: 0.43, db: 0.18, df: 0.24, droop: 0.13, reach: 0.94, r: 0.016 },
      { y: 1.18, w: 0.50, db: 0.20, df: 0.28, droop: 0.15, reach: 0.95, r: 0.017 },
      { y: 1.11, w: 0.56, db: 0.21, df: 0.31, droop: 0.17, reach: 0.96, r: 0.017 },
      { y: 1.03, w: 0.60, db: 0.22, df: 0.33, droop: 0.18, reach: 0.95, r: 0.017 },
      { y: 0.95, w: 0.63, db: 0.22, df: 0.34, droop: 0.19, reach: 0.94, r: 0.017 },
      { y: 0.87, w: 0.63, db: 0.21, df: 0.33, droop: 0.20, reach: 0.90, r: 0.017 },
      { y: 0.79, w: 0.61, db: 0.20, df: 0.31, droop: 0.20, reach: 0.80, r: 0.016 },
      { y: 0.72, w: 0.57, db: 0.19, df: 0.29, droop: 0.19, reach: 0.72, r: 0.015 },
      { y: 0.65, w: 0.51, db: 0.18, df: 0.26, droop: 0.17, reach: 0.62, r: 0.014 },
      { y: 0.58, w: 0.43, db: 0.17, df: 0.19, droop: 0.14, reach: 0.44, r: 0.013 },
      { y: 0.51, w: 0.34, db: 0.16, df: 0.14, droop: 0.11, reach: 0.32, r: 0.012 }
    ];
    return {
      humerus: createLongBoneGeometry(0.56, 0.035, 0.064, 0.056),
      radius: createLongBoneGeometry(0.47, 0.020, 0.030, 0.044),
      ulna: createLongBoneGeometry(0.49, 0.020, 0.042, 0.027),
      femur: createLongBoneGeometry(0.68, 0.044, 0.074, 0.080),
      tibia: createLongBoneGeometry(0.68, 0.038, 0.076, 0.055),
      fibula: createLongBoneGeometry(0.64, 0.018, 0.032, 0.032),
      iliac: createIliacWingGeometry(),
      ribs: ribSpecs.map((rb) => ({
        radius: rb.r,
        right: createAnatomicalRibCurve(-1, rb.y, rb.w, rb.db, rb.df, rb.droop, rb.reach),
        left: createAnatomicalRibCurve(1, rb.y, rb.w, rb.db, rb.df, rb.droop, rb.reach),
        endRight: new THREE.Vector3(-rb.w * (1.0 - rb.reach * 0.68), rb.y - rb.droop, rb.df * rb.reach),
        endLeft: new THREE.Vector3(rb.w * (1.0 - rb.reach * 0.68), rb.y - rb.droop, rb.df * rb.reach),
        ySternum: rb.y - rb.droop + 0.04
      })),
      mandibleCurve: new THREE.CatmullRomCurve3([
        new THREE.Vector3(-0.20, 0.22, -0.14),
        new THREE.Vector3(-0.17, 0.06, -0.07),
        new THREE.Vector3(-0.14, -0.03, -0.01),
        new THREE.Vector3(-0.085, -0.075, 0.08),
        new THREE.Vector3(0, -0.088, 0.125),
        new THREE.Vector3(0.085, -0.075, 0.08),
        new THREE.Vector3(0.14, -0.03, -0.01),
        new THREE.Vector3(0.17, 0.06, -0.07),
        new THREE.Vector3(0.20, 0.22, -0.14)
      ]),
      zygomaticLeft: new THREE.CatmullRomCurve3([
        new THREE.Vector3(-0.12, 0.02, 0.27),
        new THREE.Vector3(-0.21, -0.02, 0.19),
        new THREE.Vector3(-0.24, 0.01, 0.04)
      ]),
      zygomaticRight: new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.12, 0.02, 0.27),
        new THREE.Vector3(0.21, -0.02, 0.19),
        new THREE.Vector3(0.24, 0.01, 0.04)
      ]),
      clavicleCurveLeft: new THREE.CatmullRomCurve3([
        new THREE.Vector3(-0.06, -0.06, 0.17),
        new THREE.Vector3(-0.28, -0.01, 0.17),
        new THREE.Vector3(-0.56, -0.02, 0.08),
        new THREE.Vector3(-0.78, -0.02, 0.01)
      ]),
      clavicleCurveRight: new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.06, -0.06, 0.17),
        new THREE.Vector3(0.28, -0.01, 0.17),
        new THREE.Vector3(0.56, -0.02, 0.08),
        new THREE.Vector3(0.78, -0.02, 0.01)
      ]),
      pubicArchCurve: new THREE.CatmullRomCurve3([
        new THREE.Vector3(-0.23, -0.14, 0.01),
        new THREE.Vector3(-0.14, -0.22, 0.11),
        new THREE.Vector3(0, -0.24, 0.14),
        new THREE.Vector3(0.14, -0.22, 0.11),
        new THREE.Vector3(0.23, -0.14, 0.01)
      ]),
      ischialLoopLeft: new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.06, -0.22, 0.11),
        new THREE.Vector3(0.16, -0.28, 0.02),
        new THREE.Vector3(0.23, -0.18, -0.03)
      ]),
      ischialLoopRight: new THREE.CatmullRomCurve3([
        new THREE.Vector3(-0.06, -0.22, 0.11),
        new THREE.Vector3(-0.16, -0.28, 0.02),
        new THREE.Vector3(-0.23, -0.18, -0.03)
      ])
    };
  }, []);

  if (!visible) return null;

  const hasSpecificBoneTarget = showPathology && isSelected && targetBonePart && targetBonePart !== 'general';

  // Authentic cortical bone palette & micro-textured shading
  const boneIvory = '#efe8d8';
  const jointIvory = '#e3d9c5';
  const detailBone = '#d6cab3';
  const cartilageColor = '#cbd5e1'; // Costal & articular hyaline cartilage
  const intervertebralDiscColor = '#94a3b8'; // Fibrocartilage disc
  const emissiveColor = isSelected && !hasSpecificBoneTarget ? '#0284c7' : '#000000';
  const emissiveIntensity = isSelected && !hasSpecificBoneTarget ? 0.10 : 0;
  const boneRoughness = 0.42;
  const boneMetalness = 0.03;
  // When viewing deep internal organs (heart, lungs, etc.), make ribcage subtle translucent X-ray so organ issues shine through
  const boneOpacity = isSelected ? 0.99 : xrayMode ? 0.22 : 0.95;

  const isTargetPart = (part, limbIsLeft = null) => {
    if (!hasSpecificBoneTarget || targetBonePart !== part) return false;
    if (limbIsLeft === null) return true;
    return limbIsLeft === isLeftSide;
  };

  const partStyle = (part, limbIsLeft = null, baseColor = boneIvory) => {
    const active = isTargetPart(part, limbIsLeft);
    return {
      color: active ? '#ef4444' : baseColor,
      emissive: active ? '#dc2626' : emissiveColor,
      emissiveIntensity: active ? 1.15 : emissiveIntensity * 0.4,
    };
  };

  const handleBoneClick = (e, part, limbIsLeft = false) => {
    e.stopPropagation();
    if (onSelect) onSelect('bones');
    if (onSelectBonePart) onSelectBonePart(part, limbIsLeft);
  };

  return (
    <group
      position={[0, 0, 0]}
      onClick={(e) => {
        e.stopPropagation();
        if (onSelect) onSelect('bones');
      }}
    >
      {/* ---------------- CRANIUM & FACIAL SKELETON (ANATOMICAL SKULL) ---------------- */}
      <group position={[0, 1.86, 0]} onClick={(e) => handleBoneClick(e, 'skull')}>
        {/* Neurocranium Vault (Frontal Forehead, Parietal Bosses & Occipital Curve) */}
        <mesh position={[0, 0.09, -0.03]} scale={[0.31, 0.36, 0.41]}>
          <sphereGeometry args={[1, 40, 40]} />
          <meshPhysicalMaterial
            color={partStyle('skull').color}
            map={boneAlbedoMap}
            roughness={boneRoughness}
            metalness={boneMetalness}
            bumpMap={boneBumpMap}
            bumpScale={0.012}
            clearcoat={0.14}
            clearcoatRoughness={0.52}
            transparent
            opacity={boneOpacity}
            emissive={partStyle('skull').emissive}
            emissiveIntensity={partStyle('skull').emissiveIntensity}
          />
        </mesh>
        {isTargetPart('skull') && (
          <BoneFractureMarker position={[0.24, 0.18, 0.06]} label="Cranial / Skull Fracture" />
        )}

        {/* Supraorbital Brow Arch & Glabella */}
        <mesh position={[0, 0.09, 0.29]} rotation={[0, 0, Math.PI / 2]} scale={[0.036, 0.14, 0.052]}>
          <capsuleGeometry args={[1, 1.8, 8, 16]} />
          <meshPhysicalMaterial color={partStyle('skull', null, boneIvory).color} map={boneAlbedoMap} roughness={boneRoughness} bumpMap={boneBumpMap} bumpScale={0.01} emissive={partStyle('skull').emissive} emissiveIntensity={partStyle('skull').emissiveIntensity * 0.75} />
        </mesh>

        {/* Integrated Facial Plate & Recessed Orbital Sockets */}
        <mesh position={[0, -0.03, 0.21]} scale={[0.22, 0.15, 0.14]}>
          <sphereGeometry args={[1, 24, 20]} />
          <meshPhysicalMaterial color={partStyle('skull', null, detailBone).color} roughness={boneRoughness} emissive={partStyle('skull').emissive} emissiveIntensity={partStyle('skull').emissiveIntensity * 0.75} />
        </mesh>
        {[-0.105, 0.105].map((x, i) => (
          <group key={i} position={[x, 0.02, 0.275]} rotation={[0.06, x > 0 ? 0.14 : -0.14, 0]}>
            <mesh scale={[0.072, 0.070, 0.045]}>
              <sphereGeometry args={[1, 20, 20]} />
              <meshStandardMaterial color="#0b1220" roughness={0.95} />
            </mesh>
            <mesh position={[0, 0, 0.025]} scale={[1.05, 0.92, 1]}>
              <torusGeometry args={[0.068, 0.015, 10, 22]} />
              <meshPhysicalMaterial color={partStyle('skull', null, boneIvory).color} map={boneAlbedoMap} roughness={boneRoughness} />
            </mesh>
          </group>
        ))}

        {/* Cheekbone Maxillary Pillars & Zygomatic Arches */}
        <mesh>
          <tubeGeometry args={[boneGeoms.zygomaticLeft, 18, 0.022, 10, false]} />
          <meshPhysicalMaterial color={partStyle('skull', null, boneIvory).color} map={boneAlbedoMap} roughness={boneRoughness} />
        </mesh>
        <mesh>
          <tubeGeometry args={[boneGeoms.zygomaticRight, 18, 0.022, 10, false]} />
          <meshPhysicalMaterial color={partStyle('skull', null, boneIvory).color} map={boneAlbedoMap} roughness={boneRoughness} />
        </mesh>

        {/* Nasal Bone Bridge & Pyriform Nasal Aperture */}
        <mesh position={[0, 0.005, 0.33]} scale={[0.034, 0.068, 0.04]} rotation={[0.42, 0, 0]}>
          <capsuleGeometry args={[0.65, 0.7, 6, 10]} />
          <meshPhysicalMaterial color={partStyle('skull', null, boneIvory).color} roughness={boneRoughness} />
        </mesh>
        <mesh position={[0, -0.06, 0.32]} scale={[0.038, 0.065, 0.032]}>
          <coneGeometry args={[1, 1, 8]} />
          <meshStandardMaterial color="#0b1220" roughness={0.95} />
        </mesh>

        {/* Maxilla Upper Jaw + Upper & Lower Enamel Dental Arcades */}
        <mesh position={[0, -0.14, 0.255]} scale={[0.138, 0.062, 0.12]}>
          <sphereGeometry args={[1, 20, 16]} />
          <meshPhysicalMaterial color={partStyle('skull', null, detailBone).color} map={boneAlbedoMap} roughness={boneRoughness} />
        </mesh>
        {[-0.088, -0.062, -0.038, -0.013, 0.013, 0.038, 0.062, 0.088].map((tx, tIdx) => (
          <group key={`teeth_${tIdx}`}>
            <mesh position={[tx, -0.188, 0.32 - Math.abs(tx) * 0.45]} scale={[0.011, 0.019, 0.011]}>
              <capsuleGeometry args={[0.7, 0.5, 4, 8]} />
              <meshPhysicalMaterial color="#fafaf5" roughness={0.16} clearcoat={0.65} />
            </mesh>
            <mesh position={[tx * 0.94, -0.222, 0.312 - Math.abs(tx) * 0.45]} scale={[0.010, 0.018, 0.010]}>
              <capsuleGeometry args={[0.7, 0.5, 4, 8]} />
              <meshPhysicalMaterial color="#f5f5ef" roughness={0.18} clearcoat={0.6} />
            </mesh>
          </group>
        ))}

        {/* Curved U-Shaped Mandible + Chin Eminence */}
        <group position={[0, -0.25, 0.19]}>
          <mesh>
            <tubeGeometry args={[boneGeoms.mandibleCurve, 30, 0.034, 12, false]} />
            <meshPhysicalMaterial
              color={partStyle('skull').color}
              map={boneAlbedoMap}
              roughness={boneRoughness}
              bumpMap={boneBumpMap}
              bumpScale={0.01}
              emissive={partStyle('skull').emissive}
              emissiveIntensity={partStyle('skull').emissiveIntensity}
            />
          </mesh>
        </group>
      </group>

      {/* ---------------- SEGMENTED SPINAL COLUMN (COMPLETE 24 ADULT VERTEBRAE + SACRUM) ---------------- */}
      <group position={[0, 0, 0]} onClick={(e) => handleBoneClick(e, 'spine')}>
        {/* 7 Cervical Vertebrae C1-C7 (Lordotic Forward Curve) */}
        {[1.66, 1.615, 1.57, 1.525, 1.48, 1.435, 1.39].map((y, idx) => (
          <group key={`c_${idx}`} position={[0, y, -0.06 + Math.sin(idx * 0.4) * 0.02]}>
            <mesh scale={[0.072, 0.020, 0.068]}>
              <cylinderGeometry args={[1, 1, 1, 16]} />
              <meshPhysicalMaterial color={partStyle('spine').color} roughness={boneRoughness} bumpMap={boneBumpMap} bumpScale={0.008} emissive={partStyle('spine').emissive} emissiveIntensity={partStyle('spine').emissiveIntensity} />
            </mesh>
            {/* Posterior Spinous Process */}
            <mesh position={[0, 0, -0.062]} scale={[0.014, 0.012, 0.042]} rotation={[-0.2, 0, 0]}>
              <capsuleGeometry args={[0.7, 0.8, 4, 8]} />
              <meshStandardMaterial color={partStyle('spine', null, detailBone).color} roughness={boneRoughness} />
            </mesh>
          </group>
        ))}
        {/* 7 Cervical Intervertebral Discs */}
        {[1.637, 1.592, 1.547, 1.502, 1.457, 1.412, 1.365].map((y, idx) => (
          <mesh key={`cdisc_${idx}`} position={[0, y, -0.06 + Math.sin(idx * 0.4) * 0.02]} scale={[0.074, 0.013, 0.070]}>
            <cylinderGeometry args={[1, 1, 1, 16]} />
            <meshStandardMaterial color={intervertebralDiscColor} roughness={0.55} transparent opacity={0.9} />
          </mesh>
        ))}

        {/* 12 Thoracic Vertebrae T1-T12 (Kyphotic Posterior Curve) */}
        {[1.33, 1.265, 1.20, 1.135, 1.07, 1.005, 0.94, 0.875, 0.81, 0.745, 0.68, 0.615].map((y, idx) => (
          <group key={`t_${idx}`} position={[0, y, -0.18 - Math.sin((idx / 11) * Math.PI) * 0.042]}>
            <mesh scale={[0.088 + idx * 0.002, 0.028, 0.082]}>
              <cylinderGeometry args={[1, 1, 1, 16]} />
              <meshPhysicalMaterial color={partStyle('spine').color} roughness={boneRoughness} bumpMap={boneBumpMap} bumpScale={0.008} emissive={partStyle('spine').emissive} emissiveIntensity={partStyle('spine').emissiveIntensity} />
            </mesh>
            {/* Transverse Processes (Bilateral costal facets) */}
            {[-0.095, 0.095].map((x, i) => (
              <mesh key={i} position={[x, 0, -0.01]} rotation={[0, 0, Math.PI / 2]} scale={[0.014, 0.036, 0.02]}>
                <capsuleGeometry args={[0.8, 1.1, 4, 8]} />
                <meshStandardMaterial color={partStyle('spine', null, detailBone).color} roughness={boneRoughness} />
              </mesh>
            ))}
            {/* Thoracic Spinous Process */}
            <mesh position={[0, -0.016, -0.075]} scale={[0.016, 0.016, 0.052]} rotation={[-0.4, 0, 0]}>
              <capsuleGeometry args={[0.7, 0.9, 4, 8]} />
              <meshStandardMaterial color={partStyle('spine', null, jointIvory).color} roughness={boneRoughness} />
            </mesh>
          </group>
        ))}
        {/* 12 Thoracic Intervertebral Discs */}
        {[1.297, 1.232, 1.167, 1.102, 1.037, 0.972, 0.907, 0.842, 0.777, 0.712, 0.647, 0.56].map((y, idx) => (
          <mesh key={`tdisc_${idx}`} position={[0, y, -0.18 - Math.sin((idx / 11) * Math.PI) * 0.042]} scale={[0.092, 0.015, 0.088]}>
            <cylinderGeometry args={[1, 1, 1, 16]} />
            <meshStandardMaterial color={intervertebralDiscColor} roughness={0.55} transparent opacity={0.9} />
          </mesh>
        ))}

        {/* 5 Lumbar Vertebrae L1-L5 (Heavy, Broad Lordotic Vertebrae) */}
        {[0.50, 0.40, 0.30, 0.20, 0.10].map((y, idx) => (
          <group key={`l_${idx}`} position={[0, y, -0.16 + Math.sin(idx * 0.4) * 0.03]}>
            <mesh scale={[0.13, 0.055, 0.11]}>
              <cylinderGeometry args={[1, 1, 1, 18]} />
              <meshPhysicalMaterial
                color={partStyle('spine').color}
                roughness={boneRoughness}
                bumpMap={boneBumpMap}
                bumpScale={0.01}
                emissive={partStyle('spine').emissive}
                emissiveIntensity={partStyle('spine').emissiveIntensity}
              />
            </mesh>
            {isTargetPart('spine') && idx === 2 && (
              <BoneFractureMarker position={[0, 0, -0.14]} label="Spine / Vertebral Issue" />
            )}
            {/* Lumbar Transverse Wings */}
            {[-0.14, 0.14].map((x, i) => (
              <mesh key={i} position={[x, 0, 0]} rotation={[0, 0, Math.PI / 2]} scale={[0.02, 0.05, 0.026]}>
                <capsuleGeometry args={[0.8, 1.0, 4, 8]} />
                <meshStandardMaterial color={partStyle('spine', null, detailBone).color} roughness={boneRoughness} />
              </mesh>
            ))}
          </group>
        ))}
        {/* Lumbar Intervertebral Discs (including L5-S1) */}
        {[0.45, 0.35, 0.25, 0.15, 0.04].map((y, idx) => (
          <mesh key={`ldisc_${idx}`} position={[0, y, -0.16 + Math.sin(idx * 0.4) * 0.03]} scale={[0.134, 0.024, 0.115]}>
            <cylinderGeometry args={[1, 1, 1, 16]} />
            <meshStandardMaterial color={intervertebralDiscColor} roughness={0.55} transparent opacity={0.92} />
          </mesh>
        ))}

        {/* Sacrum & Coccyx (Triangular fused bone basin) */}
        <group position={[0, -0.18, -0.14]}>
          <mesh scale={[0.22, 0.28, 0.12]} rotation={[-0.3, 0, 0]}>
            <coneGeometry args={[1, 1, 6]} />
            <meshPhysicalMaterial color={partStyle('spine').color} roughness={boneRoughness} bumpMap={boneBumpMap} bumpScale={0.01} />
          </mesh>
          {/* Coccyx tip */}
          <mesh position={[0, -0.22, -0.04]} scale={[0.04, 0.08, 0.04]}>
            <coneGeometry args={[1, 1, 4]} />
            <meshStandardMaterial color={detailBone} roughness={boneRoughness} />
          </mesh>
        </group>
      </group>

      {/* ---------------- ANATOMICAL STERNUM & THORACIC CAGE (ALL 12 RIB PAIRS) ---------------- */}
      {/* Sternum (Breastbone) */}
      <group position={[0, 0.88, 0.35]} onClick={(e) => handleBoneClick(e, 'ribs')}>
        {/* Manubrium Sterni */}
        <mesh position={[0, 0.26, 0]} scale={[0.13, 0.085, 0.032]}>
          <capsuleGeometry args={[0.8, 0.8, 6, 12]} />
          <meshPhysicalMaterial
            color={partStyle('ribs', null, jointIvory).color}
            emissive={partStyle('ribs').emissive}
            emissiveIntensity={partStyle('ribs').emissiveIntensity}
            roughness={boneRoughness}
            bumpMap={boneBumpMap}
            bumpScale={0.008}
            transparent
            opacity={boneOpacity}
            depthWrite={!xrayMode}
          />
        </mesh>
        {/* Sternal Body (Gladiolus) */}
        <mesh position={[0, 0.05, 0]} scale={[0.072, 0.20, 0.026]}>
          <capsuleGeometry args={[0.8, 1.5, 6, 12]} />
          <meshPhysicalMaterial
            color={partStyle('ribs').color}
            emissive={partStyle('ribs').emissive}
            emissiveIntensity={partStyle('ribs').emissiveIntensity}
            roughness={boneRoughness}
            bumpMap={boneBumpMap}
            bumpScale={0.008}
            transparent
            opacity={boneOpacity}
            depthWrite={!xrayMode}
          />
        </mesh>
        {/* Xiphoid Process (Pointed cartilage tip) */}
        <mesh position={[0, -0.14, -0.01]} scale={[0.04, 0.08, 0.025]}>
          <coneGeometry args={[1, 1, 4]} />
          <meshStandardMaterial color={cartilageColor} roughness={0.35} transparent opacity={xrayMode ? 0.18 : 0.88} depthWrite={!xrayMode} />
        </mesh>
        {isTargetPart('ribs') && (
          <BoneFractureMarker position={[0.26, 0.06, 0.02]} label="Rib / Thoracic Fracture" />
        )}
      </group>

      {/* Complete 12 Pairs of Anatomically Curved Elliptical Ribs */}
      {boneGeoms.ribs.map((rib, i) => (
        <group key={`rib_${i}`} onClick={(e) => handleBoneClick(e, 'ribs')}>
          <mesh>
            <tubeGeometry args={[rib.right, 28, rib.radius, 10, false]} />
            <meshPhysicalMaterial
              color={partStyle('ribs').color}
              map={boneAlbedoMap}
              emissive={partStyle('ribs').emissive}
              emissiveIntensity={partStyle('ribs').emissiveIntensity}
              roughness={boneRoughness}
              metalness={boneMetalness}
              bumpMap={boneBumpMap}
              bumpScale={0.01}
              transparent
              opacity={boneOpacity}
            />
          </mesh>
          <mesh>
            <tubeGeometry args={[rib.left, 28, rib.radius, 10, false]} />
            <meshPhysicalMaterial
              color={partStyle('ribs').color}
              map={boneAlbedoMap}
              emissive={partStyle('ribs').emissive}
              emissiveIntensity={partStyle('ribs').emissiveIntensity}
              roughness={boneRoughness}
              metalness={boneMetalness}
              bumpMap={boneBumpMap}
              bumpScale={0.01}
              transparent
              opacity={boneOpacity}
            />
          </mesh>
          {/* Seamless Costal Cartilage connecting True Ribs 1-7 to Sternum & False Ribs 8-10 to Costal Margin */}
          {i < 10 && [-1, 1].map((side) => {
            const start = side === -1 ? rib.endRight : rib.endLeft;
            const targetX = i < 7 ? side * 0.055 : side * 0.16;
            const targetY = i < 7 ? rib.ySternum : 0.67 - (i - 7) * 0.05;
            const targetZ = 0.34;
            const dx = targetX - start.x;
            const dy = targetY - start.y;
            const dz = targetZ - start.z;
            const len = Math.hypot(dx, dy, dz);
            const curve = new THREE.LineCurve3(start, new THREE.Vector3(targetX, targetY, targetZ));
            return len > 0.02 ? (
              <mesh key={`cart_${i}_${side}`}>
                <tubeGeometry args={[curve, 6, 0.013, 8, false]} />
                <meshPhysicalMaterial color={cartilageColor} roughness={0.32} clearcoat={0.25} transparent opacity={xrayMode ? 0.16 : 0.88} />
              </mesh>
            ) : null;
          })}
        </group>
      ))}

      {/* ---------------- PECTORAL GIRDLE & UPPER LIMBS (SEAMLESS SHOULDER-CLAVICLE-ARM) ---------------- */}
      {/* Clavicles (Anatomical S-Shaped Collarbones spanning Sternum to Acromion) */}
      <group position={[0, 1.22, 0.16]} onClick={(e) => handleBoneClick(e, 'arm', false)}>
        <mesh>
          <tubeGeometry args={[boneGeoms.clavicleCurveLeft, 22, 0.024, 12, false]} />
          <meshPhysicalMaterial color={partStyle('arm', false).color} map={boneAlbedoMap} roughness={boneRoughness} bumpMap={boneBumpMap} bumpScale={0.01} emissive={partStyle('arm', false).emissive} emissiveIntensity={partStyle('arm', false).emissiveIntensity} />
        </mesh>
        <mesh onClick={(e) => handleBoneClick(e, 'arm', true)}>
          <tubeGeometry args={[boneGeoms.clavicleCurveRight, 22, 0.024, 12, false]} />
          <meshPhysicalMaterial color={partStyle('arm', true).color} map={boneAlbedoMap} roughness={boneRoughness} bumpMap={boneBumpMap} bumpScale={0.01} emissive={partStyle('arm', true).emissive} emissiveIntensity={partStyle('arm', true).emissiveIntensity} />
        </mesh>
      </group>

      {/* Scapulae & Acromion Shoulder Bridges */}
      {[-1, 1].map((side, i) => {
        const isLeft = side > 0;
        return (
          <group key={`scap_${i}`} position={[side * 0.42, 1.02, -0.24]} rotation={[0.06, side * -0.22, side * -0.10]} onClick={(e) => handleBoneClick(e, 'arm', isLeft)}>
            <mesh scale={[0.20, 0.25, 0.030]}>
              <coneGeometry args={[1, 1.5, 4]} />
              <meshPhysicalMaterial color={boneIvory} map={boneAlbedoMap} roughness={boneRoughness} bumpMap={boneBumpMap} bumpScale={0.01} />
            </mesh>
            {/* Scapular Spine extending out to Acromion over Shoulder Socket */}
            <mesh position={[side * 0.14, 0.12, 0.08]} rotation={[0, side * -0.35, Math.PI / 2 - side * 0.18]} scale={[0.020, 0.22, 0.024]}>
              <capsuleGeometry args={[0.9, 1.5, 6, 10]} />
              <meshPhysicalMaterial color={jointIvory} map={boneAlbedoMap} roughness={boneRoughness} />
            </mesh>
          </group>
        );
      })}

      {/* Bilateral Arms: Sculpted Humerus, Dual-Bone Forearm (Radius + Ulna), 8-Carpal Wrist & 5-Ray Hand */}
      {[-0.80, 0.80].map((x, i) => {
        const isLeft = x > 0;
        const armStyle = partStyle('arm', isLeft);
        const forearmStyle = partStyle('forearm', isLeft);
        const handStyle = partStyle('hand', isLeft);
        const thumbStyle = targetBonePart === 'thumb' ? partStyle('thumb', isLeft) : handStyle;
        return (
          <group key={`arm_${i}`} position={[x, 0.75, 0]}>
            {/* Glenohumeral Humeral Head seated under Acromion */}
            <mesh position={[0, 0.42, 0]} scale={[0.064, 0.064, 0.064]}>
              <sphereGeometry args={[1, 20, 20]} />
              <meshPhysicalMaterial color={armStyle.color} map={boneAlbedoMap} roughness={0.38} clearcoat={0.2} emissive={armStyle.emissive} emissiveIntensity={armStyle.emissiveIntensity * 0.4} />
            </mesh>

            {/* Humerus (Sculpted Upper Arm Bone with Epiphyseal Flares) */}
            <mesh
              geometry={boneGeoms.humerus}
              position={[0, 0.12, 0]}
              rotation={[0, 0, isLeft ? -0.05 : 0.05]}
              onClick={(e) => handleBoneClick(e, 'arm', isLeft)}
            >
              <meshPhysicalMaterial
                color={armStyle.color}
                map={boneAlbedoMap}
                roughness={boneRoughness}
                bumpMap={boneBumpMap}
                bumpScale={0.014}
                clearcoat={0.14}
                emissive={armStyle.emissive}
                emissiveIntensity={armStyle.emissiveIntensity}
              />
            </mesh>
            {isTargetPart('arm', isLeft) && (
              <BoneFractureMarker position={[0, 0.12, 0.06]} label="Upper Arm / Humerus Fracture" />
            )}

            {/* Elbow Trochlea & Olecranon Articulation */}
            <mesh position={[0, -0.17, 0]} rotation={[0, 0, Math.PI / 2]} scale={[0.040, 0.054, 0.044]}>
              <capsuleGeometry args={[1, 1.3, 8, 14]} />
              <meshPhysicalMaterial color={jointIvory} map={boneAlbedoMap} roughness={0.42} />
            </mesh>

            {/* Forearm: Sculpted Radius (Lateral) and Ulna (Medial) Dual Bones */}
            <group position={[0, -0.46, 0]} onClick={(e) => handleBoneClick(e, 'forearm', isLeft)}>
              <mesh geometry={boneGeoms.radius} position={[isLeft ? 0.032 : -0.032, 0, 0]}>
                <meshPhysicalMaterial
                  color={forearmStyle.color}
                  map={boneAlbedoMap}
                  roughness={boneRoughness}
                  bumpMap={boneBumpMap}
                  bumpScale={0.012}
                  clearcoat={0.14}
                  emissive={forearmStyle.emissive}
                  emissiveIntensity={forearmStyle.emissiveIntensity}
                />
              </mesh>
              <mesh geometry={boneGeoms.ulna} position={[isLeft ? -0.030 : 0.030, 0, -0.01]}>
                <meshPhysicalMaterial
                  color={isTargetPart('forearm', isLeft) ? '#ef4444' : detailBone}
                  map={boneAlbedoMap}
                  roughness={boneRoughness}
                  bumpMap={boneBumpMap}
                  bumpScale={0.012}
                  clearcoat={0.14}
                  emissive={forearmStyle.emissive}
                  emissiveIntensity={forearmStyle.emissiveIntensity}
                />
              </mesh>
              {isTargetPart('forearm', isLeft) && (
                <BoneFractureMarker position={[0, -0.10, 0.05]} label="Wrist / Forearm (Radius & Ulna) Fracture" />
              )}
            </group>

            {/* Wrist 8-Carpal Rows & 5-Ray Anatomical Hand */}
            <group position={[0, -0.73, 0]} onClick={(e) => handleBoneClick(e, 'hand', isLeft)}>
              {/* Proximal & Distal Carpal Bone Rows (8 Carpal Bones) */}
              {[-0.025, -0.008, 0.009, 0.026].map((cx, cIdx) => (
                <group key={`carpal_col_${cIdx}`}>
                  <mesh position={[cx, 0.014, 0]} scale={[0.015, 0.013, 0.014]}>
                    <sphereGeometry args={[1, 10, 10]} />
                    <meshPhysicalMaterial color={isTargetPart('hand', isLeft) ? '#ef4444' : jointIvory} map={boneAlbedoMap} roughness={0.44} emissive={handStyle.emissive} emissiveIntensity={handStyle.emissiveIntensity} />
                  </mesh>
                  <mesh position={[cx * 1.05, -0.006, 0.002]} scale={[0.015, 0.013, 0.014]}>
                    <sphereGeometry args={[1, 10, 10]} />
                    <meshPhysicalMaterial color={isTargetPart('hand', isLeft) ? '#ef4444' : detailBone} map={boneAlbedoMap} roughness={0.44} emissive={handStyle.emissive} emissiveIntensity={handStyle.emissiveIntensity} />
                  </mesh>
                </group>
              ))}
              {/* 4 Metacarpal Rays + Proximal/Distal Phalanges + Knuckle Spheres */}
              {[-0.036, -0.012, 0.012, 0.036].map((mx, fIdx) => {
                const fanAngle = mx * -2.2;
                const fingerLen = fIdx === 1 || fIdx === 2 ? 0.095 : 0.08;
                return (
                  <group key={`ray_${fIdx}`} position={[mx * 0.9, -0.032, 0]} rotation={[0, 0, fanAngle]}>
                    {/* Metacarpal shaft */}
                    <mesh position={[0, -0.025, 0]} scale={[0.009, 0.038, 0.009]}>
                      <capsuleGeometry args={[0.9, 1.8, 6, 10]} />
                      <meshPhysicalMaterial
                        color={handStyle.color}
                        roughness={boneRoughness}
                        bumpMap={boneBumpMap}
                        bumpScale={0.008}
                        emissive={handStyle.emissive}
                        emissiveIntensity={handStyle.emissiveIntensity}
                      />
                    </mesh>
                    {/* MCP Knuckle */}
                    <mesh position={[0, -0.052, 0]} scale={[0.012, 0.012, 0.012]}>
                      <sphereGeometry args={[1, 10, 10]} />
                      <meshStandardMaterial color={isTargetPart('hand', isLeft) ? '#f87171' : jointIvory} roughness={0.42} />
                    </mesh>
                    {/* Proximal & Distal Finger Phalanges */}
                    <mesh position={[0, -0.052 - fingerLen * 0.45, 0.004]} scale={[0.008, fingerLen * 0.48, 0.008]}>
                      <capsuleGeometry args={[0.85, 1.5, 6, 10]} />
                      <meshPhysicalMaterial
                        color={handStyle.color}
                        roughness={boneRoughness}
                        emissive={handStyle.emissive}
                        emissiveIntensity={handStyle.emissiveIntensity}
                      />
                    </mesh>
                    <mesh position={[0, -0.052 - fingerLen * 0.95, 0.008]} scale={[0.0068, fingerLen * 0.36, 0.0068]}>
                      <capsuleGeometry args={[0.8, 1.3, 6, 8]} />
                      <meshPhysicalMaterial
                        color={handStyle.color}
                        roughness={boneRoughness}
                        emissive={handStyle.emissive}
                        emissiveIntensity={handStyle.emissiveIntensity}
                      />
                    </mesh>
                  </group>
                );
              })}
              {/* Articulated Opposable Thumb */}
              <group
                position={[isLeft ? 0.044 : -0.044, -0.022, 0.012]}
                rotation={[0.1, 0, isLeft ? 0.58 : -0.58]}
                onClick={(e) => handleBoneClick(e, 'thumb', isLeft)}
              >
                <mesh position={[0, -0.025, 0]} scale={[0.010, 0.032, 0.010]}>
                  <capsuleGeometry args={[0.85, 1.4, 6, 10]} />
                  <meshPhysicalMaterial
                    color={thumbStyle.color}
                    roughness={boneRoughness}
                    emissive={thumbStyle.emissive}
                    emissiveIntensity={thumbStyle.emissiveIntensity}
                  />
                </mesh>
                <mesh position={[0, -0.062, 0.003]} scale={[0.0085, 0.025, 0.0085]}>
                  <capsuleGeometry args={[0.8, 1.3, 6, 8]} />
                  <meshPhysicalMaterial
                    color={thumbStyle.color}
                    roughness={boneRoughness}
                    emissive={thumbStyle.emissive}
                    emissiveIntensity={thumbStyle.emissiveIntensity}
                  />
                </mesh>
              </group>
              {isTargetPart('thumb', isLeft) && (
                <BoneFractureMarker position={[isLeft ? 0.068 : -0.068, -0.055, 0.045]} label="Thumb (1st Ray) Fracture" />
              )}
              {isTargetPart('hand', isLeft) && (
                <BoneFractureMarker position={[0, -0.075, 0.05]} label="Hand Bone Fracture" />
              )}
            </group>
          </group>
        );
      })}

      {/* ---------------- PELVIC GIRDLE (COHESIVE SACROILIAC & PUBIC ARCH BASIN) ---------------- */}
      <group position={[0, -0.28, 0]}>
        {[-0.22, 0.22].map((x, i) => (
          <group
            key={`iliac_${i}`}
            position={[x, 0.04, -0.05]}
            rotation={[0.14, x > 0 ? -0.48 : 0.48, x > 0 ? -0.16 : 0.16]}
            scale={[x > 0 ? 1.28 : -1.28, 1.18, 1]}
          >
            <mesh geometry={boneGeoms.iliac} position={[0, 0, -0.014]}>
              <meshPhysicalMaterial
                color={boneIvory}
                map={boneAlbedoMap}
                roughness={boneRoughness}
                bumpMap={boneBumpMap}
                bumpScale={0.012}
                clearcoat={0.14}
                emissive={emissiveColor}
                emissiveIntensity={emissiveIntensity * 0.4}
              />
            </mesh>
          </group>
        ))}

        {/* Continuous Superior Pubic Arch & Bilateral Ischial Loops */}
        <mesh>
          <tubeGeometry args={[boneGeoms.pubicArchCurve, 26, 0.032, 12, false]} />
          <meshPhysicalMaterial color={jointIvory} map={boneAlbedoMap} roughness={boneRoughness} bumpMap={boneBumpMap} bumpScale={0.01} />
        </mesh>
        <mesh>
          <tubeGeometry args={[boneGeoms.ischialLoopLeft, 18, 0.025, 10, false]} />
          <meshPhysicalMaterial color={detailBone} map={boneAlbedoMap} roughness={boneRoughness} />
        </mesh>
        <mesh>
          <tubeGeometry args={[boneGeoms.ischialLoopRight, 18, 0.025, 10, false]} />
          <meshPhysicalMaterial color={detailBone} map={boneAlbedoMap} roughness={boneRoughness} />
        </mesh>

        {/* Pubic Symphysis Fibrocartilage Pad */}
        <mesh position={[0, -0.24, 0.125]} scale={[0.028, 0.046, 0.036]}>
          <capsuleGeometry args={[0.8, 0.8, 6, 12]} />
          <meshStandardMaterial color={cartilageColor} roughness={0.4} transparent opacity={0.9} />
        </mesh>

        {/* Acetabular Hip Sockets cradling Femoral Heads */}
        {[-0.23, 0.23].map((x, i) => (
          <mesh key={`acet_${i}`} position={[x, -0.18, -0.01]} scale={[0.072, 0.072, 0.072]}>
            <sphereGeometry args={[1, 18, 18]} />
            <meshPhysicalMaterial color={detailBone} roughness={0.4} />
          </mesh>
        ))}
      </group>

      {/* ---------------- LOWER EXTREMITIES (FEMUR, PATELLA, TIBIA/FIBULA & FOOT) ---------------- */}
      {[-0.26, 0.26].map((x, i) => {
        const isLeft = x > 0;
        return (
          <group key={`leg_${i}`} position={[x, -0.46, 0]}>
            {/* Femoral Head Seated in Acetabulum */}
            <mesh position={[isLeft ? -0.035 : 0.035, -0.01, -0.01]} scale={[0.060, 0.060, 0.060]}>
              <sphereGeometry args={[1, 18, 18]} />
              <meshPhysicalMaterial color={jointIvory} map={boneAlbedoMap} roughness={0.38} />
            </mesh>

            {/* Femoral Neck & Greater Trochanter */}
            <mesh position={[isLeft ? -0.005 : 0.005, -0.055, -0.005]} scale={[0.032, 0.072, 0.032]} rotation={[0, 0, isLeft ? 0.62 : -0.62]}>
              <capsuleGeometry args={[0.85, 1.1, 8, 14]} />
              <meshPhysicalMaterial color={detailBone} map={boneAlbedoMap} roughness={boneRoughness} />
            </mesh>
            <mesh position={[isLeft ? 0.035 : -0.035, -0.085, 0]} scale={[0.046, 0.056, 0.044]}>
              <sphereGeometry args={[1, 14, 14]} />
              <meshPhysicalMaterial color={boneIvory} map={boneAlbedoMap} roughness={boneRoughness} />
            </mesh>

            {/* Femur (Sculpted Thigh Bone Shaft via LatheGeometry) */}
            <group position={[0, -0.42, 0]} rotation={[0, 0, isLeft ? -0.04 : 0.04]} onClick={(e) => handleBoneClick(e, 'femur', isLeft)}>
              {(() => {
                const femurStyle = partStyle('femur', isLeft);
                return (
                  <mesh geometry={boneGeoms.femur}>
                    <meshPhysicalMaterial
                      color={femurStyle.color}
                      map={boneAlbedoMap}
                      roughness={boneRoughness}
                      metalness={boneMetalness}
                      bumpMap={boneBumpMap}
                      bumpScale={0.014}
                      clearcoat={0.15}
                      transparent
                      opacity={boneOpacity}
                      emissive={femurStyle.emissive}
                      emissiveIntensity={femurStyle.emissiveIntensity}
                    />
                  </mesh>
                );
              })()}

              {/* Fracture Callout Line & Cortical Stress Zone (ONLY when Femur is the target bone) */}
              {isTargetPart('femur', isLeft) && (
                <BoneFractureMarker position={[0, 0, 0.05]} label="Femur / Thigh Fracture" />
              )}
            </group>

            {/* Distal Femoral Condyles & Smooth Meniscus Cartilage (No Box Primitives) */}
            <group position={[0, -0.74, 0]}>
              <mesh position={[-0.036, 0, -0.01]} scale={[0.046, 0.056, 0.056]}>
                <sphereGeometry args={[1, 18, 18]} />
                <meshPhysicalMaterial color={jointIvory} map={boneAlbedoMap} roughness={0.4} />
              </mesh>
              <mesh position={[0.036, 0, -0.01]} scale={[0.046, 0.056, 0.056]}>
                <sphereGeometry args={[1, 18, 18]} />
                <meshPhysicalMaterial color={jointIvory} map={boneAlbedoMap} roughness={0.4} />
              </mesh>
              {/* Articular Meniscus Pad */}
              <mesh position={[0, -0.034, -0.008]} scale={[0.088, 0.014, 0.062]}>
                <cylinderGeometry args={[1, 1, 1, 18]} />
                <meshPhysicalMaterial color={cartilageColor} roughness={0.28} clearcoat={0.3} transparent opacity={0.88} />
              </mesh>
              {/* Trochlear Groove Saddle */}
              <mesh position={[0, 0.01, 0.02]} rotation={[0, 0, Math.PI / 2]} scale={[0.032, 0.044, 0.03]}>
                <capsuleGeometry args={[0.9, 0.9, 6, 12]} />
                <meshPhysicalMaterial color={detailBone} roughness={boneRoughness} />
              </mesh>
            </group>

            {/* Patella (Floating Kneecap Bone) */}
            <mesh position={[0, -0.74, 0.09]} scale={[0.065, 0.075, 0.045]} onClick={(e) => handleBoneClick(e, 'knee', isLeft)}>
              <sphereGeometry args={[1, 16, 16]} />
              <meshStandardMaterial
                color={partStyle('knee', isLeft, detailBone).color}
                roughness={boneRoughness}
                emissive={partStyle('knee', isLeft, detailBone).emissive}
                emissiveIntensity={partStyle('knee', isLeft, detailBone).emissiveIntensity}
              />
            </mesh>
            {isTargetPart('knee', isLeft) && (
              <BoneFractureMarker position={[0, -0.74, 0.12]} label="Knee Joint Issue" />
            )}

            {/* Lower Leg: Sculpted Tibia (Shin bone) & Slender Fibula */}
            <group position={[0, -1.14, 0]} onClick={(e) => handleBoneClick(e, 'lower_leg', isLeft)}>
              {/* Tibial Plateau (Medial and Lateral Plateau Condyles) */}
              <mesh position={[isLeft ? -0.015 : 0.015, 0.35, 0]} scale={[0.095, 0.026, 0.075]}>
                <cylinderGeometry args={[1, 0.9, 1, 18]} />
                <meshStandardMaterial color={jointIvory} roughness={0.45} />
              </mesh>
              {/* Tibial Tuberosity */}
              <mesh position={[isLeft ? -0.015 : 0.015, 0.28, 0.04]} scale={[0.024, 0.04, 0.022]}>
                <sphereGeometry args={[1, 12, 12]} />
                <meshStandardMaterial color={detailBone} roughness={boneRoughness} />
              </mesh>
              {/* Sculpted Tibia Shaft */}
              <mesh geometry={boneGeoms.tibia} position={[isLeft ? -0.015 : 0.015, 0, 0]}>
                <meshPhysicalMaterial
                  color={partStyle('lower_leg', isLeft).color}
                  map={boneAlbedoMap}
                  roughness={boneRoughness}
                  bumpMap={boneBumpMap}
                  bumpScale={0.014}
                  clearcoat={0.14}
                  emissive={partStyle('lower_leg', isLeft).emissive}
                  emissiveIntensity={partStyle('lower_leg', isLeft).emissiveIntensity}
                />
              </mesh>
              {/* Sculpted Fibula */}
              <mesh geometry={boneGeoms.fibula} position={[isLeft ? 0.062 : -0.062, -0.02, -0.01]}>
                <meshPhysicalMaterial
                  color={partStyle('lower_leg', isLeft, detailBone).color}
                  map={boneAlbedoMap}
                  roughness={boneRoughness}
                  bumpMap={boneBumpMap}
                  bumpScale={0.010}
                  emissive={partStyle('lower_leg', isLeft, detailBone).emissive}
                  emissiveIntensity={partStyle('lower_leg', isLeft, detailBone).emissiveIntensity}
                />
              </mesh>
              {isTargetPart('lower_leg', isLeft) && (
                <BoneFractureMarker position={[0, 0, 0.07]} label="Lower Leg / Tibia Fracture" />
              )}
            </group>

            {/* Ankle Talus & Malleoli */}
            <mesh position={[0, -1.50, 0]} rotation={[0, 0, Math.PI / 2]} scale={[0.036, 0.045, 0.048]}>
              <capsuleGeometry args={[1, 1.2, 8, 12]} />
              <meshStandardMaterial
                color={partStyle('foot', isLeft, jointIvory).color}
                roughness={0.48}
                emissive={partStyle('foot', isLeft, jointIvory).emissive}
                emissiveIntensity={partStyle('foot', isLeft, jointIvory).emissiveIntensity}
              />
            </mesh>

            {/* Anatomical 5-Ray Foot: Calcaneus Heel & Metatarsal Rays */}
            <group position={[0, -1.56, 0.04]} onClick={(e) => handleBoneClick(e, 'foot', isLeft)}>
              <mesh position={[0, -0.01, -0.07]} rotation={[Math.PI / 2, 0, 0]} scale={[0.042, 0.055, 0.042]}>
                <capsuleGeometry args={[0.9, 1.2, 8, 12]} />
                <meshPhysicalMaterial
                  color={partStyle('foot', isLeft, detailBone).color}
                  roughness={boneRoughness}
                  emissive={partStyle('foot', isLeft, detailBone).emissive}
                  emissiveIntensity={partStyle('foot', isLeft, detailBone).emissiveIntensity}
                />
              </mesh>
              {[-0.034, -0.016, 0.002, 0.020, 0.036].map((tx, tIdx) => (
                <mesh
                  key={`mray_${tIdx}`}
                  position={[tx, -0.028, 0.095]}
                  rotation={[Math.PI / 2 - 0.12, 0, -tx * 1.4]}
                  scale={[0.0085, 0.085, 0.0085]}
                >
                  <capsuleGeometry args={[0.85, 1.7, 6, 8]} />
                  <meshPhysicalMaterial
                    color={partStyle('foot', isLeft).color}
                    roughness={boneRoughness}
                    emissive={partStyle('foot', isLeft).emissive}
                    emissiveIntensity={partStyle('foot', isLeft).emissiveIntensity}
                  />
                </mesh>
              ))}
              {isTargetPart('foot', isLeft) && (
                <BoneFractureMarker position={[0, 0.02, 0.10]} label="Foot / Ankle Fracture" />
              )}
            </group>
          </group>
        );
      })}
    </group>
  );
}

// ==============================================================================
// 10. PROCEDURAL 3D MESHES: FULL-BODY STRIATED MUSCULAR SYSTEM
// ==============================================================================
function MusclesMesh({ visible = true }) {
  const { albedo: muscleAlbedo, bump: muscleBump } = React.useMemo(() => getMuscleTextures(), []);
  const mGeoms = React.useMemo(() => ({
    pec: (() => {
      const s = new THREE.Shape();
      s.moveTo(0.02, 0.12);
      s.bezierCurveTo(0.16, 0.16, 0.34, 0.14, 0.42, 0.04);
      s.bezierCurveTo(0.32, -0.06, 0.22, -0.15, 0.03, -0.13);
      s.bezierCurveTo(0.0, -0.05, 0.0, 0.05, 0.02, 0.12);
      return new THREE.ExtrudeGeometry(s, { depth: 0.055, bevelEnabled: true, bevelThickness: 0.022, bevelSize: 0.018, bevelSegments: 4 });
    })(),
    bicep: createMuscleBellyGeometry(0.46, 0.072, 0.032, 0.026, 0.55),
    forearmFlexor: createMuscleBellyGeometry(0.44, 0.064, 0.048, 0.024, 0.68),
    quad: createMuscleBellyGeometry(0.64, 0.115, 0.075, 0.052, 0.62),
    calf: createMuscleBellyGeometry(0.58, 0.084, 0.052, 0.022, 0.66),
    scm: createMuscleBellyGeometry(0.34, 0.028, 0.018, 0.014, 0.55)
  }), []);

  if (!visible) return null;

  const muscleProps = {
    map: muscleAlbedo,
    bumpMap: muscleBump,
    bumpScale: 0.016,
    roughness: 0.40,
    clearcoat: 0.22,
    clearcoatRoughness: 0.45,
    transparent: true,
    opacity: 0.72
  };

  return (
    <group position={[0, 0, 0]} raycast={() => null}>
      {/* Sternocleidomastoid Neck Muscles */}
      {[-1, 1].map((side) => (
        <mesh
          key={`scm_${side}`}
          geometry={mGeoms.scm}
          position={[side * 0.065, 1.44, 0.08]}
          rotation={[0.25, 0, side * -0.26]}
        >
          <meshPhysicalMaterial color="#dc2626" {...muscleProps} />
        </mesh>
      ))}

      {/* Trapezius Upper Back Hood */}
      {[-1, 1].map((side) => (
        <mesh
          key={`trap_${side}`}
          position={[side * 0.28, 1.24, -0.18]}
          rotation={[0.15, side * -0.22, side * -0.45]}
          scale={[0.22, 0.11, 0.08]}
        >
          <capsuleGeometry args={[0.8, 1.4, 8, 14]} />
          <meshPhysicalMaterial color="#b91c1c" {...muscleProps} />
        </mesh>
      ))}

      {/* Fan-Shaped Pectoralis Major Muscles + Clavicular Fascicles */}
      {[-1, 1].map((side) => (
        <group
          key={`pec_${side}`}
          position={[side * 0.02, 0.96, 0.29]}
          rotation={[-0.14, side * -0.24, 0]}
          scale={[side, 1.05, 1]}
        >
          <mesh geometry={mGeoms.pec} position={[0, 0, -0.02]}>
            <meshPhysicalMaterial color="#dc2626" {...muscleProps} />
          </mesh>
        </group>
      ))}

      {/* Rectus Abdominis (Sculpted 6-Pack Core + Linea Alba Tendon Band) */}
      <mesh position={[0, 0.36, 0.29]} scale={[0.014, 0.30, 0.016]}>
        <capsuleGeometry args={[0.8, 1.4, 6, 10]} />
        <meshStandardMaterial color="#e7dfd0" roughness={0.5} transparent opacity={0.62} />
      </mesh>
      {[-0.085, 0.085].map((x, i) => (
        <group key={`abs_${i}`} position={[x, 0.36, 0.275]}>
          {[0.16, 0.02, -0.12, -0.25].map((y, j) => (
            <mesh key={j} position={[0, y, 0]} scale={[0.072, 0.056, 0.036]}>
              <sphereGeometry args={[1, 14, 14]} />
              <meshPhysicalMaterial color="#b91c1c" {...muscleProps} />
            </mesh>
          ))}
        </group>
      ))}

      {/* External Obliques (Lateral Core Wrap) */}
      {[-1, 1].map((side) => (
        <mesh
          key={`oblique_${side}`}
          position={[side * 0.32, 0.34, 0.08]}
          rotation={[0.08, side * 0.4, side * -0.14]}
          scale={[0.085, 0.28, 0.16]}
        >
          <capsuleGeometry args={[0.9, 1.2, 8, 14]} />
          <meshPhysicalMaterial color="#991b1b" {...muscleProps} opacity={0.64} />
        </mesh>
      ))}

      {/* Upper Limbs: Deltoids, Biceps, Triceps & Forearm Flexors/Extensors */}
      {[-0.80, 0.80].map((x, i) => {
        const isLeft = x > 0;
        return (
          <group key={`m_arm_${i}`} position={[x, 0.75, 0]}>
            {/* Multi-Head Deltoid Shoulder Cap */}
            <mesh position={[isLeft ? 0.02 : -0.02, 0.40, 0]} scale={[0.105, 0.145, 0.105]} rotation={[0, 0, isLeft ? -0.18 : 0.18]}>
              <sphereGeometry args={[1, 20, 20]} />
              <meshPhysicalMaterial color="#dc2626" {...muscleProps} />
            </mesh>
            {/* Biceps Brachii (Anterior) */}
            <mesh geometry={mGeoms.bicep} position={[0, 0.13, 0.032]} rotation={[0, 0, isLeft ? -0.05 : 0.05]}>
              <meshPhysicalMaterial color="#dc2626" {...muscleProps} />
            </mesh>
            {/* Triceps Brachii (Posterior) */}
            <mesh geometry={mGeoms.bicep} position={[0, 0.14, -0.032]} rotation={[0, 0, isLeft ? -0.05 : 0.05]}>
              <meshPhysicalMaterial color="#991b1b" {...muscleProps} />
            </mesh>
            {/* Forearm Brachioradialis & Flexor Belly tapering to wrist tendons */}
            <mesh geometry={mGeoms.forearmFlexor} position={[0, -0.44, 0.01]}>
              <meshPhysicalMaterial color="#b91c1c" {...muscleProps} />
            </mesh>
          </group>
        );
      })}

      {/* Lower Limbs & Gluteals: Gluteus Maximus, Quadriceps, Hamstrings, Patellar Tendon & Calves */}
      {[-0.26, 0.26].map((x, i) => {
        const isLeft = x > 0;
        return (
          <group key={`m_leg_${i}`} position={[x, -0.46, 0]}>
            {/* Gluteus Maximus (Posterior Pelvic Wrap) */}
            <mesh position={[isLeft ? 0.02 : -0.02, 0.06, -0.14]} scale={[0.15, 0.16, 0.12]}>
              <sphereGeometry args={[1, 18, 18]} />
              <meshPhysicalMaterial color="#b91c1c" {...muscleProps} opacity={0.68} />
            </mesh>
            {/* Quadriceps Femoris Belly */}
            <mesh geometry={mGeoms.quad} position={[0, -0.39, 0.032]} rotation={[0, 0, isLeft ? -0.04 : 0.04]}>
              <meshPhysicalMaterial color="#dc2626" {...muscleProps} />
            </mesh>
            {/* Hamstrings (Posterior Thigh) */}
            <mesh geometry={mGeoms.quad} position={[0, -0.40, -0.042]} rotation={[0, 0, isLeft ? -0.04 : 0.04]} scale={[0.92, 0.96, 0.85]}>
              <meshPhysicalMaterial color="#991b1b" {...muscleProps} />
            </mesh>
            {/* Patellar Quadriceps Tendon Strap */}
            <mesh position={[0, -0.74, 0.095]} scale={[0.042, 0.11, 0.022]}>
              <capsuleGeometry args={[0.8, 1.2, 6, 10]} />
              <meshStandardMaterial color="#ebe3d2" roughness={0.45} transparent opacity={0.75} />
            </mesh>
            {/* Gastrocnemius Calf Belly & Tibialis Anterior */}
            <mesh geometry={mGeoms.calf} position={[0, -1.10, -0.045]}>
              <meshPhysicalMaterial color="#b91c1c" {...muscleProps} />
            </mesh>
            <mesh geometry={mGeoms.calf} position={[isLeft ? -0.02 : 0.02, -1.12, 0.025]} scale={[0.68, 0.92, 0.65]}>
              <meshPhysicalMaterial color="#dc2626" {...muscleProps} opacity={0.62} />
            </mesh>
            {/* Achilles Tendon */}
            <mesh position={[0, -1.42, -0.062]} scale={[0.020, 0.14, 0.018]}>
              <capsuleGeometry args={[0.8, 1.4, 6, 10]} />
              <meshStandardMaterial color="#e7dfd0" roughness={0.4} transparent opacity={0.78} />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}

// ==============================================================================
// 11. PROCEDURAL 3D MESHES: FULL-BODY REALISTIC TRANSLUCENT DERMAL SKIN
// ==============================================================================
function SkinMesh({ visible = false, opacity = 0.24 }) {
  const sGeoms = React.useMemo(() => ({
    torso: createTorsoSkinGeometry(),
    upperArm: createLimbSkinGeometry(0.58, 0.105, 0.092, 0.075),
    forearm: createLimbSkinGeometry(0.50, 0.078, 0.064, 0.048),
    thigh: createLimbSkinGeometry(0.76, 0.165, 0.135, 0.105),
    calf: createLimbSkinGeometry(0.76, 0.102, 0.092, 0.062)
  }), []);

  if (!visible) return null;

  const skinOpacity = Math.max(0.18, opacity);
  const skinMatProps = {
    color: '#efc4a8',
    roughness: 0.42,
    metalness: 0.02,
    sheen: 0.45,
    sheenColor: '#fde8d8',
    clearcoat: 0.14,
    clearcoatRoughness: 0.55,
    transparent: true,
    opacity: skinOpacity,
    depthWrite: false,
    side: THREE.DoubleSide
  };

  return (
    <group raycast={() => null}>
      {/* Anatomical Head, Jaw & Cranium Silhouette */}
      <mesh position={[0, 1.90, 0.01]} scale={[0.37, 0.44, 0.43]}>
        <sphereGeometry args={[1, 32, 32]} />
        <meshPhysicalMaterial {...skinMatProps} />
      </mesh>
      <mesh position={[0, 1.66, 0.12]} scale={[0.21, 0.20, 0.23]}>
        <sphereGeometry args={[1, 20, 20]} />
        <meshPhysicalMaterial {...skinMatProps} />
      </mesh>

      {/* Sculpted Anatomical Torso & Neck Sleeve */}
      <mesh geometry={sGeoms.torso} position={[0, 0.46, 0]} scale={[1.38, 1, 0.86]}>
        <meshPhysicalMaterial {...skinMatProps} />
      </mesh>

      {/* Bilateral Upper Limb Skin Sleeves (Shoulders, Arms, Forearms & Hands) */}
      {[-0.80, 0.80].map((x, i) => {
        const isLeft = x > 0;
        return (
          <group key={`s_arm_${i}`} position={[x, 0.75, 0]}>
            <mesh position={[isLeft ? -0.02 : 0.02, 0.41, 0]} scale={[0.13, 0.13, 0.12]}>
              <sphereGeometry args={[1, 20, 20]} />
              <meshPhysicalMaterial {...skinMatProps} />
            </mesh>
            <mesh geometry={sGeoms.upperArm} position={[0, 0.12, 0]} rotation={[0, 0, isLeft ? -0.05 : 0.05]}>
              <meshPhysicalMaterial {...skinMatProps} />
            </mesh>
            <mesh geometry={sGeoms.forearm} position={[0, -0.45, 0]}>
              <meshPhysicalMaterial {...skinMatProps} />
            </mesh>
            <mesh position={[0, -0.80, 0]} scale={[0.068, 0.105, 0.032]}>
              <sphereGeometry args={[1, 16, 16]} />
              <meshPhysicalMaterial {...skinMatProps} />
            </mesh>
          </group>
        );
      })}

      {/* Bilateral Lower Limb Skin Sleeves (Hips, Thighs, Knees, Calves & Feet) */}
      {[-0.26, 0.26].map((x, i) => {
        const isLeft = x > 0;
        return (
          <group key={`s_leg_${i}`} position={[x, -0.46, 0]}>
            <mesh geometry={sGeoms.thigh} position={[0, -0.40, 0]} rotation={[0, 0, isLeft ? -0.04 : 0.04]}>
              <meshPhysicalMaterial {...skinMatProps} />
            </mesh>
            <mesh geometry={sGeoms.calf} position={[0, -1.14, 0]}>
              <meshPhysicalMaterial {...skinMatProps} />
            </mesh>
            <mesh position={[0, -1.58, 0.08]} rotation={[Math.PI / 2 - 0.08, 0, 0]} scale={[0.075, 0.16, 0.055]}>
              <capsuleGeometry args={[0.9, 1.2, 8, 12]} />
              <meshPhysicalMaterial {...skinMatProps} />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}

// ==============================================================================
// MAIN COMPONENT: Anatomy3DCanvas
// ==============================================================================
export default function Anatomy3DCanvas({
  selectedOrgan = 'heart',
  onSelectOrgan,
  onSelectBonePart = null,
  pathologyData = null,
  highlightedOrgan = null,
  onFindDoctor = null
}) {
  const [hoveredOrgan, setHoveredOrgan] = useState(null);
  const [autoRotate, setAutoRotate] = useState(false);
  const [layers, setLayers] = useState({
    skin: false,
    muscles: false,
    bones: true,
    vessels: true,
    organs: true
  });
  const [skinOpacity, setSkinOpacity] = useState(0.18);
  const [showPathology, setShowPathology] = useState(true);
  const [manualBoneSelection, setManualBoneSelection] = useState({ part: null, isLeft: false });
  const [audioPlaying, setAudioPlaying] = useState(false);
  const audioContextRef = useRef(null);
  const audioIntervalRef = useRef(null);
  const controlsRef = useRef();
  const { language, t, tr } = useLanguage();
  const navigate = useNavigate();

  // Active target organ: either from report highlight or user selection
  const effectiveOrgan = highlightedOrgan || selectedOrgan;
  const isVerifiedAnatomy = Boolean(
    pathologyData &&
    pathologyData?.validation?.status !== 'failed_blocked' &&
    String(pathologyData?.anatomical_region || '').toLowerCase() !== 'uncertain' &&
    String(pathologyData?.severity || '').toLowerCase() !== 'verification needed'
  );
  const hasActiveProblem = Boolean(
    isVerifiedAnatomy &&
    pathologyData && (
      (pathologyData.severity && !['normal', 'verification needed'].includes(pathologyData.severity.toLowerCase())) ||
      (Array.isArray(pathologyData.parameters) && pathologyData.parameters.some(p => p.status !== 'Normal'))
    )
  );
  const xrayRibcage = Boolean(
    layers.organs && effectiveOrgan && effectiveOrgan !== 'bones' && hasActiveProblem
  );

  // Stethoscope Heartbeat Synthesizer
  const toggleStethoscopeAudio = () => {
    if (audioPlaying) {
      if (audioIntervalRef.current) clearInterval(audioIntervalRef.current);
      setAudioPlaying(false);
      return;
    }
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!audioContextRef.current) audioContextRef.current = new AudioCtx();
      const ctx = audioContextRef.current;
      if (ctx.state === 'suspended') ctx.resume();

      const playBeats = () => {
        const osc1 = ctx.createOscillator();
        const gain1 = ctx.createGain();
        osc1.type = 'sine';
        osc1.frequency.setValueAtTime(58, ctx.currentTime);
        osc1.frequency.exponentialRampToValueAtTime(35, ctx.currentTime + 0.12);
        gain1.gain.setValueAtTime(0.5, ctx.currentTime);
        gain1.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.12);
        osc1.connect(gain1);
        gain1.connect(ctx.destination);
        osc1.start(ctx.currentTime);
        osc1.stop(ctx.currentTime + 0.12);

        const osc2 = ctx.createOscillator();
        const gain2 = ctx.createGain();
        osc2.type = 'sine';
        osc2.frequency.setValueAtTime(75, ctx.currentTime + 0.18);
        osc2.frequency.exponentialRampToValueAtTime(42, ctx.currentTime + 0.32);
        gain2.gain.setValueAtTime(0.4, ctx.currentTime + 0.18);
        gain2.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.32);
        osc2.connect(gain2);
        gain2.connect(ctx.destination);
        osc2.start(ctx.currentTime + 0.18);
        osc2.stop(ctx.currentTime + 0.32);
      };

      playBeats();
      audioIntervalRef.current = setInterval(playBeats, 850);
      setAudioPlaying(true);
    } catch (err) {
      console.warn('Audio synthesis not supported:', err);
    }
  };

  useEffect(() => {
    return () => {
      if (audioIntervalRef.current) clearInterval(audioIntervalRef.current);
    };
  }, []);

  useEffect(() => {
    setManualBoneSelection({ part: null, isLeft: false });
  }, [pathologyData?.canvas_bone_part, pathologyData?.bone_part, pathologyData?.condition_name, pathologyData?.organ_display]);

  const detectedBonePart = effectiveOrgan === 'bones' && hasActiveProblem ? detectTargetBonePart(pathologyData) : null;
  const targetBonePart = effectiveOrgan === 'bones' ? (manualBoneSelection.part || detectedBonePart) : null;
  const boneContextText = `${pathologyData?.condition_name || ''} ${pathologyData?.primary_finding || ''} ${pathologyData?.organ_display || ''}`.toLowerCase();
  const isLeftSide = manualBoneSelection.part ? manualBoneSelection.isLeft : /\bleft\b/.test(boneContextText);

  const handleBonePartSelect = (partId, limbIsLeft = false) => {
    setManualBoneSelection({ part: partId, isLeft: limbIsLeft });
    if (onSelectBonePart) {
      const opt = BONE_REGION_OPTIONS.find(o => o.id === partId);
      onSelectBonePart(partId, opt?.display || partId, limbIsLeft);
    }
  };

  const initialPreset = effectiveOrgan === 'bones' && targetBonePart
    ? getBoneCameraPreset(targetBonePart, isLeftSide)
    : (ORGAN_CAMERA_PRESETS[effectiveOrgan] || { target: [0, 0.6, 0], pos: [0, 0.8, 4.4] });

  const handleView = (x, y, z) => {
    if (controlsRef.current) {
      controlsRef.current.object.position.set(x, y, z);
      controlsRef.current.target.set(0, 0.6, 0);
      controlsRef.current.update();
    }
  };

  const handleZoom = (factor) => {
    if (controlsRef.current) {
      controlsRef.current.object.position.multiplyScalar(factor);
      controlsRef.current.update();
    }
  };

  const toggleLayer = (key) => {
    setLayers(prev => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div className="relative w-full h-[620px] bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950 rounded-3xl overflow-hidden shadow-2xl border border-slate-800">
      {/* 3D Scene Viewport */}
      <CanvasErrorBoundary>
        <Canvas
          camera={{ position: initialPreset.pos, fov: 42 }}
          className="cursor-grab active:cursor-grabbing"
        >
        <CameraFocusController
          organ={effectiveOrgan}
          bonePart={targetBonePart}
          isLeftSide={isLeftSide}
          focusKey={pathologyData?.condition_name || effectiveOrgan}
          controlsRef={controlsRef}
        />
        <hemisphereLight args={['#e0f2fe', '#0f172a', 0.65]} />
        <ambientLight intensity={0.45} />
        <directionalLight position={[4.5, 8, 5.5]} intensity={1.55} color="#fff7ed" />
        <directionalLight position={[-5, 3, -4]} intensity={0.85} color="#38bdf8" />
        <directionalLight position={[0, -3, 4]} intensity={0.45} color="#fef3c7" />
        <pointLight position={[0, 1.4, 2.6]} intensity={0.7} color="#ffffff" />

        {/* Medical Scanner Floor Pedestal Ring */}
        <mesh position={[0, -2.36, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.92, 1.18, 48]} />
          <meshBasicMaterial color="#0ea5e9" transparent opacity={0.22} side={THREE.DoubleSide} />
        </mesh>

        <group position={[0, -0.2, 0]}>
          {/* Layer 1: Skin Outer Contour */}
          <SkinMesh visible={layers.skin} opacity={skinOpacity} />

          {/* Layer 2: Muscular System */}
          <MusclesMesh visible={layers.muscles} />

          {/* Layer 3: Skeletal Frame */}
          <SkeletalMesh
            visible={layers.bones}
            isSelected={effectiveOrgan === 'bones'}
            showPathology={showPathology && hasActiveProblem}
            onSelect={onSelectOrgan}
            onSelectBonePart={handleBonePartSelect}
            xrayMode={xrayRibcage}
            targetBonePart={targetBonePart || 'general'}
            isLeftSide={isLeftSide}
          />

          {/* Layer 3B: Systemic Arteries & Veins */}
          <VascularNetworkMesh visible={layers.vessels} />

          {/* Layer 4: Internal Organs */}
          {layers.organs && (
            <>
              <BrainMesh
                isSelected={effectiveOrgan === 'brain'}
                isHovered={hoveredOrgan === 'brain'}
                onSelect={onSelectOrgan}
                onHover={setHoveredOrgan}
                showPathology={showPathology && effectiveOrgan === 'brain' && hasActiveProblem}
                language={language}
              />
              <HeartMesh
                isSelected={effectiveOrgan === 'heart'}
                isHovered={hoveredOrgan === 'heart'}
                onSelect={onSelectOrgan}
                onHover={setHoveredOrgan}
                showPathology={showPathology && effectiveOrgan === 'heart' && hasActiveProblem}
                language={language}
                pathologyData={pathologyData}
              />
              <LungsMesh
                isSelected={effectiveOrgan === 'lungs'}
                isHovered={hoveredOrgan === 'lungs'}
                onSelect={onSelectOrgan}
                onHover={setHoveredOrgan}
                showPathology={showPathology && effectiveOrgan === 'lungs' && hasActiveProblem}
                dimmed={Boolean(effectiveOrgan && effectiveOrgan !== 'bones' && effectiveOrgan !== 'lungs')}
              />
              <LiverMesh
                isSelected={effectiveOrgan === 'liver'}
                isHovered={hoveredOrgan === 'liver'}
                onSelect={onSelectOrgan}
                onHover={setHoveredOrgan}
                showPathology={showPathology && effectiveOrgan === 'liver' && hasActiveProblem}
                dimmed={Boolean(effectiveOrgan && effectiveOrgan !== 'bones' && effectiveOrgan !== 'liver')}
              />
              <StomachMesh
                isSelected={effectiveOrgan === 'stomach'}
                isHovered={hoveredOrgan === 'stomach'}
                onSelect={onSelectOrgan}
                onHover={setHoveredOrgan}
                showPathology={showPathology && effectiveOrgan === 'stomach' && hasActiveProblem}
                dimmed={Boolean(effectiveOrgan && effectiveOrgan !== 'bones' && effectiveOrgan !== 'stomach')}
              />
              <PancreasMesh
                isSelected={effectiveOrgan === 'pancreas'}
                isHovered={hoveredOrgan === 'pancreas'}
                onSelect={onSelectOrgan}
                onHover={setHoveredOrgan}
                showPathology={showPathology && effectiveOrgan === 'pancreas' && hasActiveProblem}
                dimmed={Boolean(effectiveOrgan && effectiveOrgan !== 'bones' && effectiveOrgan !== 'pancreas')}
              />
              <KidneysMesh
                isSelected={effectiveOrgan === 'kidneys'}
                isHovered={hoveredOrgan === 'kidneys'}
                onSelect={onSelectOrgan}
                onHover={setHoveredOrgan}
                showPathology={showPathology && effectiveOrgan === 'kidneys' && hasActiveProblem}
                dimmed={Boolean(effectiveOrgan && effectiveOrgan !== 'bones' && effectiveOrgan !== 'kidneys')}
              />
              <IntestinesMesh
                isSelected={effectiveOrgan === 'intestines'}
                isHovered={hoveredOrgan === 'intestines'}
                onSelect={onSelectOrgan}
                onHover={setHoveredOrgan}
                showPathology={showPathology && effectiveOrgan === 'intestines' && hasActiveProblem}
                dimmed={Boolean(effectiveOrgan && effectiveOrgan !== 'bones' && effectiveOrgan !== 'intestines')}
              />
            </>
          )}
        </group>

        <OrbitControls
          ref={controlsRef}
          enablePan={true}
          autoRotate={autoRotate}
          autoRotateSpeed={1.8}
          minDistance={1.1}
          maxDistance={8}
          maxPolarAngle={Math.PI * 0.95}
          minPolarAngle={0.05}
        />
        </Canvas>
      </CanvasErrorBoundary>

      {/* Top Left: 360 Rotation & Camera Controls */}
      <div className="absolute top-4 left-4 flex flex-wrap items-center gap-1.5 bg-slate-900/90 backdrop-blur-md p-1.5 rounded-2xl border border-slate-700/80 shadow-lg text-xs text-white z-10">
        <button
          type="button"
          onClick={() => handleView(0, 0.8, 4.4)}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-sky-600 transition-colors"
          title={tr('Front View', 'सामने का दृश्य', 'पुढील दृश्य')}
        >
          <Eye className="w-3.5 h-3.5 text-sky-400" />
          <span>{tr('Front', 'सामने', 'समोर')}</span>
        </button>
        <button
          type="button"
          onClick={() => handleView(0, 0.8, -4.4)}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-sky-600 transition-colors"
          title={tr('Back View', 'पीछे का दृश्य', 'मागील दृश्य')}
        >
          <RotateCw className="w-3.5 h-3.5 text-sky-400" />
          <span>{tr('Back', 'पीछे', 'मागे')}</span>
        </button>
        <button
          type="button"
          onClick={() => handleZoom(0.85)}
          className="p-1.5 rounded-xl bg-slate-800 hover:bg-sky-600 transition-colors"
          title={tr('Zoom In', 'ज़ूम इन', 'मोठे करा')}
        >
          <ZoomIn className="w-3.5 h-3.5 text-emerald-400" />
        </button>
        <button
          type="button"
          onClick={() => handleZoom(1.15)}
          className="p-1.5 rounded-xl bg-slate-800 hover:bg-sky-600 transition-colors"
          title={tr('Zoom Out', 'ज़ूम आउट', 'लहान करा')}
        >
          <ZoomOut className="w-3.5 h-3.5 text-amber-400" />
        </button>
        <button
          type="button"
          onClick={() => setAutoRotate(!autoRotate)}
          className={`flex items-center gap-1 px-2.5 py-1.5 rounded-xl transition-colors ${
            autoRotate ? 'bg-sky-600 text-white font-bold' : 'bg-slate-800 hover:bg-slate-700 text-slate-300'
          }`}
          title={tr('Auto Rotate 360', '360° घुमाएँ', '३६०° फिरवा')}
        >
          <RotateCw className={`w-3.5 h-3.5 ${autoRotate ? 'animate-spin' : ''}`} />
          <span>360°</span>
        </button>
        <button
          type="button"
          onClick={() => handleView(0, 0.8, 4.4)}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
          title={t('view_reset')}
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>{t('view_reset')}</span>
        </button>
      </div>

      {/* Top Right: Stethoscope & Pathology Simulation */}
      <div className="absolute top-4 right-4 flex items-center gap-2 z-10">
        <button
          type="button"
          onClick={toggleStethoscopeAudio}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all shadow-md ${
            audioPlaying
              ? 'bg-rose-600 text-white animate-pulse'
              : 'bg-slate-900/90 hover:bg-slate-800 text-slate-200 border border-slate-700'
          }`}
          title="Heartbeat & Stethoscope Sound"
        >
          {audioPlaying ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
          <span>{audioPlaying ? tr('Stethoscope ON', 'स्टेथोस्कोप चालू', 'स्टेथोस्कोप सुरू') : tr('Stethoscope Audio', 'दिल की धड़कन सुनें', 'हृदयाचे ठोके ऐका')}</span>
        </button>
      </div>

      {/* Anatomical Layer Switches: Skin | Muscles | Bones | Internal Organs */}
      <div className="absolute top-16 left-4 flex flex-wrap items-center gap-1.5 bg-slate-950/85 backdrop-blur-md p-1.5 rounded-2xl border border-slate-800 shadow-xl z-10 text-xs">
        <span className="text-[10px] uppercase font-bold tracking-wider text-slate-400 px-2 flex items-center gap-1">
          <Layers className="w-3.5 h-3.5 text-sky-400" />
          {tr('Layers:', 'परतें:', 'स्तर:')}
        </span>
        <button
          type="button"
          onClick={() => toggleLayer('skin')}
          className={`px-3 py-1.5 rounded-xl font-bold transition-all ${
            layers.skin ? 'bg-amber-500 text-slate-950 shadow-xs' : 'bg-slate-900 text-slate-400 hover:text-white'
          }`}
        >
          🛡️ {tr('Skin', 'त्वचा', 'त्वचा')}
        </button>
        <button
          type="button"
          onClick={() => toggleLayer('muscles')}
          className={`px-3 py-1.5 rounded-xl font-bold transition-all ${
            layers.muscles ? 'bg-rose-600 text-white shadow-xs' : 'bg-slate-900 text-slate-400 hover:text-white'
          }`}
        >
          💪 {tr('Muscles', 'मांसपेशियां', 'स्नायू')}
        </button>
        <button
          type="button"
          onClick={() => toggleLayer('bones')}
          className={`px-3 py-1.5 rounded-xl font-bold transition-all ${
            layers.bones ? 'bg-sky-500 text-slate-950 shadow-xs' : 'bg-slate-900 text-slate-400 hover:text-white'
          }`}
        >
          🦴 {tr('Skeleton & Bones', 'कंकाल व हड्डियां', 'हाडे व सांगाडा')}
        </button>
        <button
          type="button"
          onClick={() => toggleLayer('vessels')}
          className={`px-3 py-1.5 rounded-xl font-bold transition-all ${
            layers.vessels ? 'bg-red-500 text-white shadow-xs' : 'bg-slate-900 text-slate-400 hover:text-white'
          }`}
        >
          🩸 {tr('Vessels', 'रक्तवाहिनियां', 'रक्तवाहिन्या')}
        </button>
        <button
          type="button"
          onClick={() => toggleLayer('organs')}
          className={`px-3 py-1.5 rounded-xl font-bold transition-all ${
            layers.organs ? 'bg-emerald-500 text-slate-950 shadow-xs' : 'bg-slate-900 text-slate-400 hover:text-white'
          }`}
        >
          🫀 {tr('Internal Organs', 'आंतरिक अंग', 'अंतर्गत अवयव')}
        </button>
        {layers.skin && (
          <div className="flex items-center gap-1.5 pl-2 pr-1 text-[11px] text-amber-300 font-bold border-l border-slate-700">
            <span>{tr('Skin:', 'त्वचा:', 'त्वचा:')}</span>
            <input
              type="range"
              min="0.18"
              max="0.85"
              step="0.05"
              value={skinOpacity}
              onChange={(e) => setSkinOpacity(parseFloat(e.target.value))}
              className="w-16 accent-amber-400 cursor-pointer"
              title="Adjust Skin Layer Opacity"
            />
          </div>
        )}
      </div>

      {/* Active Target Callout Pill (React DOM overlay for zero portal unmount bugs) */}
      {showPathology && hasActiveProblem && effectiveOrgan && (effectiveOrgan !== 'bones' || (targetBonePart && targetBonePart !== 'general')) && (
        <div className="absolute top-28 left-4 z-10 pointer-events-none select-none bg-rose-950/95 border border-rose-400/80 text-white px-3 py-1.5 rounded-xl shadow-xl text-xs font-black flex items-center gap-2 max-w-[calc(100%-2rem)]">
          <span className="w-2 h-2 rounded-full bg-rose-400 animate-ping shrink-0" />
          <span className="truncate">
            {effectiveOrgan === 'bones'
              ? `${tr('🦴 Fracture Localized:', '🦴 फ्रैक्चर चिह्नित:', '🦴 फ्रॅक्चर निश्चित केले:')} ${(() => {
                  const found = BONE_REGION_OPTIONS.find(o => o.id === targetBonePart);
                  if (!found) return targetBonePart;
                  return language === 'hi' ? found.display_hi : language === 'mr' ? found.display_mr : found.display;
                })()}${isLeftSide ? tr(' (Left)', ' (बायां)', ' (डावा)') : ''}`
              : (() => {
                  const organIssueTitle = {
                    heart: tr('❤️ Heart Issue Localized', '❤️ हृदय समस्या चिह्नित', '❤️ हृदय समस्या निश्चित'),
                    brain: tr('🧠 Brain / Neuro Issue Localized', '🧠 मस्तिष्क समस्या चिह्नित', '🧠 मेंदू समस्या निश्चित'),
                    lungs: tr('🫁 Lung / Respiratory Issue Localized', '🫁 फेफड़े समस्या चिह्नित', '🫁 फुफ्फुस समस्या निश्चित'),
                    liver: tr('🟤 Liver Issue Localized', '🟤 लिवर समस्या चिह्नित', '🟤 यकृत समस्या निश्चित'),
                    stomach: tr('🟢 Stomach Issue Localized', '🟢 आमाशय समस्या चिह्नित', '🟢 जठर समस्या निश्चित'),
                    pancreas: tr('🩸 Pancreas / Sugar Issue Localized', '🩸 पैंक्रियाज / शुगर समस्या', '🩸 स्वादुपिंड / साखर समस्या'),
                    kidneys: tr('🟣 Kidney Issue Localized', '🟣 किडनी समस्या चिह्नित', '🟣 किडनी समस्या निश्चित'),
                    intestines: tr('🪱 Intestinal Issue Localized', '🪱 आंत समस्या चिह्नित', '🪱 आतडी समस्या निश्चित'),
                  }[effectiveOrgan] || tr('🩺 Issue Localized', '🩺 समस्या चिह्नित', '🩺 समस्या निश्चित');
                  return `${organIssueTitle} (${pathologyData?.condition_name || tr('Abnormal Finding', 'असामान्य निष्कर्ष', 'असामान्य तपासणी')})`;
                })()}
          </span>
        </div>
      )}

      {/* Pathology Report Overlay Card (when report finding is active) */}
      {pathologyData && (
        <div className="absolute top-24 right-4 w-84 max-w-[calc(100%-2rem)] max-h-[320px] overflow-y-auto bg-slate-900/95 backdrop-blur-md p-4 rounded-2xl border-2 border-amber-500/80 shadow-2xl z-20 text-white animate-fade-in">
          <div className="flex items-start justify-between gap-2 border-b border-slate-800 pb-2.5">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-xl bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-400">
                <AlertTriangle className="w-4 h-4" />
              </div>
              <div>
                <p className="text-[10px] uppercase font-black text-amber-400 tracking-wider">
                  {effectiveOrgan ? `${effectiveOrgan.toUpperCase()} 3D Issues` : 'Report Finding'}
                </p>
                <h4 className="font-extrabold text-sm text-white line-clamp-2">
                  {pathologyData.condition_name || pathologyData.condition || pathologyData.title || 'Identified Finding'}
                </h4>
              </div>
            </div>
            <span className={`text-[10px] px-2 py-0.5 rounded-full font-black uppercase shrink-0 ${
              pathologyData.severity === 'Critical' ? 'bg-rose-600 text-white animate-pulse' :
              pathologyData.severity === 'Severe' ? 'bg-orange-600 text-white' :
              pathologyData.severity === 'Moderate' ? 'bg-amber-500 text-slate-950' : 'bg-sky-600 text-white'
            }`}>
              {pathologyData.severity || 'Moderate'}
            </span>
          </div>

          {/* Biomarker Variance List for Selected Organ: What issues are here */}
          {Array.isArray(pathologyData.parameters) && pathologyData.parameters.length > 0 ? (
            <div className="mt-2.5 space-y-1.5 bg-slate-950/80 p-2.5 rounded-xl border border-rose-500/40">
              <p className="text-[10px] text-rose-400 font-black uppercase tracking-wider flex items-center gap-1">
                <Activity className="w-3 h-3 text-rose-400" />
                <span>Issues Detected in {effectiveOrgan?.toUpperCase()}:</span>
              </p>
              <div className="space-y-1.5 pt-0.5">
                {pathologyData.parameters.map((p, idx) => (
                  <div
                    key={idx}
                    className={`text-[11px] px-2.5 py-1.5 rounded-lg font-semibold flex items-center justify-between gap-2 ${
                      p.status === 'High' ? 'bg-rose-950/90 text-rose-200 border border-rose-800/80' :
                      p.status === 'Low' ? 'bg-amber-950/90 text-amber-200 border border-amber-800/80' :
                      'bg-slate-800 text-slate-300 border border-slate-700'
                    }`}
                  >
                    <div>
                      <span className="text-white font-bold">{p.name}</span>
                      {p.reference_range && (
                        <span className="block text-[9px] text-slate-400">Safe: {p.reference_range}</span>
                      )}
                    </div>
                    <div className="text-right shrink-0">
                      <strong className="text-white">{p.value} {p.unit}</strong>
                      <span className={`block text-[9px] uppercase font-black ${p.status === 'High' ? 'text-rose-400' : 'text-amber-400'}`}>
                        {p.status}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : Array.isArray(pathologyData.pathological_details) && pathologyData.pathological_details.length > 0 ? (
            <div className="mt-2.5 space-y-1 bg-slate-950/80 p-2.5 rounded-xl border border-amber-500/40">
              <p className="text-[10px] text-amber-400 font-black uppercase tracking-wider">{tr('Key Clinical Findings:', 'मुख्य चिकित्सा निष्कर्ष:', 'मुख्य वैद्यकीय निष्कर्ष:')}</p>
              {pathologyData.pathological_details.map((obs, idx) => (
                <div key={idx} className="text-[11px] text-slate-200 flex items-start gap-1.5 pt-0.5">
                  <span className="text-amber-400 font-bold">&bull;</span>
                  <span><strong>{obs.region}:</strong> {obs.finding}</span>
                </div>
              ))}
            </div>
          ) : null}

          <p className="text-[11px] text-slate-300 mt-2.5 leading-relaxed line-clamp-4">
            {pathologyData.primary_finding || (
              typeof pathologyData.simple_explanation === 'object' && pathologyData.simple_explanation !== null
                ? (pathologyData.simple_explanation[language] || pathologyData.simple_explanation.en || Object.values(pathologyData.simple_explanation)[0])
                : (pathologyData.simple_explanation || pathologyData.guidance || 'Identified pathological area from clinical investigation.')
            )}
          </p>

          <div className="mt-3 bg-slate-950/60 p-2.5 rounded-xl border border-slate-800 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-[10px] text-slate-400 uppercase font-semibold">{tr('Suggested Doctor', 'सुझाए गए डॉक्टर', 'शिफारस डॉक्टर')}</p>
              <p className="text-xs font-bold text-sky-400 leading-snug">{pathologyData.specialist_recommended || tr('General Physician', 'सामान्य चिकित्सक', 'फिजिशियन')}</p>
            </div>
            <button
              type="button"
              onClick={() => {
                if (onFindDoctor) {
                  onFindDoctor(pathologyData);
                } else {
                  navigate(`/doctors?specialization=${encodeURIComponent(pathologyData.specialist_recommended || '')}&affected_organ=${effectiveOrgan}&severity=${pathologyData.severity || ''}`);
                }
              }}
              className="px-3 py-1.5 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-bold flex items-center gap-1 shadow-md transition-all hover:scale-105 shrink-0"
            >
              <span>{tr('Doctors', 'डॉक्टर', 'डॉक्टर')}</span>
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Interactive Bone Fracture Site Selector (shown whenever Bones are active) */}
      {effectiveOrgan === 'bones' && (
        <div className="absolute bottom-14 left-4 right-4 flex flex-col items-center gap-1.5 z-10 pointer-events-none">
          <div className="pointer-events-auto bg-slate-950/90 backdrop-blur-md px-3 py-2 rounded-2xl border border-rose-500/40 shadow-2xl max-w-full flex flex-wrap items-center justify-center gap-1.5">
            <span className="text-[10px] uppercase font-black tracking-wider text-rose-300 px-1.5">
              {hasActiveProblem && targetBonePart && targetBonePart !== 'general'
                ? tr('Fractured Bone:', 'फ्रैक्चर वाली हड्डी:', 'फ्रॅक्चर झालेले हाड:')
                : tr('Inspect Skeleton / Select Bone:', 'कंकाल / हड्डी चुनें:', 'हाड निवडा व पहा:')}
            </span>
            {BONE_REGION_OPTIONS.map(opt => {
              const active = targetBonePart === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => handleBonePartSelect(opt.id, isLeftSide)}
                  className={`px-2.5 py-1 rounded-xl text-[11px] font-bold transition-all ${
                    active
                      ? 'bg-rose-600 text-white ring-2 ring-rose-300 shadow-md scale-105'
                      : 'bg-slate-800/90 text-slate-300 hover:bg-slate-700 hover:text-white border border-slate-700'
                  }`}
                >
                  {language === 'hi' ? opt.label_hi : language === 'mr' ? opt.label_mr : opt.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Bottom: Organ Quick Selector Badges */}
      <div className="absolute bottom-4 left-4 right-4 flex flex-wrap items-center justify-center gap-1.5 z-10">
        {[
          { code: 'brain', label: language === 'mr' ? 'मेंदू' : language === 'hi' ? 'मस्तिष्क' : 'Brain', color: 'bg-pink-600' },
          { code: 'heart', label: language === 'mr' ? 'हृदय' : language === 'hi' ? 'हृदय' : 'Heart', color: 'bg-red-600' },
          { code: 'lungs', label: language === 'mr' ? 'फुफ्फुसे' : language === 'hi' ? 'फेफड़े' : 'Lungs', color: 'bg-sky-600' },
          { code: 'liver', label: language === 'mr' ? 'यकृत' : language === 'hi' ? 'लिवर' : 'Liver', color: 'bg-amber-600' },
          { code: 'stomach', label: language === 'mr' ? 'जठर (पोट)' : language === 'hi' ? 'आमाशय' : 'Stomach', color: 'bg-emerald-600' },
          { code: 'pancreas', label: language === 'mr' ? 'स्वादुपिंड' : language === 'hi' ? 'पैंक्रियाज' : 'Pancreas', color: 'bg-yellow-600' },
          { code: 'kidneys', label: language === 'mr' ? 'मूत्रपिंड' : language === 'hi' ? 'किडनी' : 'Kidneys', color: 'bg-purple-600' },
          { code: 'intestines', label: language === 'mr' ? 'आतडी' : language === 'hi' ? 'आंतें' : 'Intestines', color: 'bg-orange-600' },
          { code: 'bones', label: language === 'mr' ? 'हाडे व सांगाडा' : language === 'hi' ? 'कंकाल' : 'Bones', color: 'bg-cyan-600' }
        ].map(item => (
          <button
            key={item.code}
            type="button"
            onClick={() => onSelectOrgan && onSelectOrgan(item.code)}
            className={`px-3 py-1 rounded-full text-xs font-bold text-white transition-all transform hover:scale-105 shadow-md flex items-center gap-1.5 ${
              effectiveOrgan === item.code
                ? `${item.color} ring-2 ring-white ring-offset-2 ring-offset-slate-900 scale-105`
                : 'bg-slate-900/90 hover:bg-slate-800 text-slate-200 border border-slate-700'
            }`}
          >
            <span className={`w-2 h-2 rounded-full ${item.color}`}></span>
            <span>{item.label}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
