import { initializeApp } from "firebase/app";
import { getAuth } from "firebase/auth";
import { getFirestore } from "firebase/firestore";
import { getStorage, ref, uploadBytes, uploadString, getDownloadURL } from "firebase/storage";
import { getAnalytics, isSupported } from "firebase/analytics";

// Medikiosk Web App Firebase configuration
export const firebaseConfig = {
  apiKey: "AIzaSyBJRz7ENgPgG0cOz7x0yJ0hdOue1ZW0nwk",
  authDomain: "medikiosk-9138e.firebaseapp.com",
  projectId: "medikiosk-9138e",
  storageBucket: "medikiosk-9138e.firebasestorage.app",
  messagingSenderId: "1018150392951",
  appId: "1:1018150392951:web:fff30f0bdd93b8000d2272",
  measurementId: "G-6SPPQ8JED3"
};

// Initialize Firebase app
const app = initializeApp(firebaseConfig);

// Initialize core services
export const auth = getAuth(app);
export const db = getFirestore(app);
export const storage = getStorage(app);

// Initialize Analytics conditionally (safely guards against SSR / privacy blockers)
export let analytics = null;
if (typeof window !== "undefined") {
  isSupported()
    .then((supported) => {
      if (supported) {
        analytics = getAnalytics(app);
      }
    })
    .catch(() => {});
}

/**
 * Uploads a file (PDF, image, lab report) to Firebase Cloud Storage.
 * @param {File} file - The file object from <input type="file">
 * @param {string} [customPath] - Optional custom path in storage
 * @returns {Promise<{ downloadUrl: string, fullPath: string, name: string, size: number }>}
 */
export async function uploadFileToStorage(file, customPath) {
  if (!file) throw new Error("No file provided for upload.");

  const timestamp = Date.now();
  const sanitizedName = file.name.replace(/[^a-zA-Z0-9.-]/g, "_");
  const storagePath = customPath || `medical_reports/${timestamp}_${sanitizedName}`;

  const storageReference = ref(storage, storagePath);
  const snapshot = await uploadBytes(storageReference, file);
  const downloadUrl = await getDownloadURL(snapshot.ref);

  return {
    downloadUrl,
    fullPath: snapshot.metadata.fullPath,
    name: file.name,
    size: file.size,
    contentType: snapshot.metadata.contentType,
    timeCreated: snapshot.metadata.timeCreated
  };
}

/**
 * Uploads a base64 Data URL (e.g. from canvas or webcam) to Firebase Cloud Storage.
 * @param {string} base64DataUrl - Data URL starting with "data:image/...;base64,"
 * @param {string} [customPath] - Optional custom path in storage
 * @returns {Promise<{ downloadUrl: string, fullPath: string, contentType: string, timeCreated: string }>}
 */
export async function uploadBase64ToStorage(base64DataUrl, customPath) {
  if (!base64DataUrl || typeof base64DataUrl !== 'string') {
    throw new Error("Invalid base64 image data.");
  }

  const timestamp = Date.now();
  const storagePath = customPath || `captures/${timestamp}.jpg`;
  const storageReference = ref(storage, storagePath);

  // 'data_url' parses format "data:image/jpeg;base64,..."
  const snapshot = await uploadString(storageReference, base64DataUrl, 'data_url');
  const downloadUrl = await getDownloadURL(snapshot.ref);

  return {
    downloadUrl,
    fullPath: snapshot.metadata.fullPath,
    contentType: snapshot.metadata.contentType,
    timeCreated: snapshot.metadata.timeCreated
  };
}

export default app;
