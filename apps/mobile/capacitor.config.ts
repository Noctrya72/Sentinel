import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'fr.noctrya.sentinel.mobile',
  appName: 'Sentinel',
  webDir: 'dist',
  android: {
    allowMixedContent: true, // V1 uses HTTP only to RFC1918 private LAN addresses.
  },
  plugins: {
    CapacitorBarcodeScanner: {
      cameraDirection: 'BACK',
    },
  },
};

export default config;
