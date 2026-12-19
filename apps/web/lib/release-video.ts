/** Stop decoding and close the media request when a live tile is retired. */
export function releaseVideo(video: HTMLVideoElement) {
  video.pause();
  video.removeAttribute("src");
  // Removing a playing element alone can leave its resource selection running.
  // load() resets it after src removal and releases its network connection.
  video.load();
}
