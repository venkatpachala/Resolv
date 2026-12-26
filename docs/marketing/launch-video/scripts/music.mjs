// Adds the music to out/hook.mp4 and writes out/hook-music.mp4. Needs ffmpeg. Usage: npm run music
// The track starts at 36.177 s so that its big hit lands on the last scene, 5.833 s into the film.
import { execFileSync } from 'node:child_process';
const mix = [
  '[1:a]aresample=48000,atrim=start=36.177:duration=7.0333,asetpts=PTS-STARTPTS,afade=t=in:d=0.03,volume=1dB[m]',
  '[2:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:2.40,volume=-10dB,adelay=3433:all=1[r]',
  '[m][r]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.75:level=false:attack=2:release=60,afade=t=out:st=6.35:d=0.683:curve=qsin[a]',
].join(';');
execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', 'out/hook.mp4', '-i', 'audio/perspire-713517-preview-hq.mp3', '-i', 'audio/riser-subtle-859482-preview-hq.mp3',
  '-filter_complex', mix, '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', 'out/hook-music.mp4'], { stdio: 'inherit' });
console.log('out/hook-music.mp4');
