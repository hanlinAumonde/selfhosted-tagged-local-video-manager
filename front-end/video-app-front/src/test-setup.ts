// Browser APIs that jsdom does not implement. Only stub what the app actually calls;
// a spec that cares about the result should override the stub itself.

if (!window.matchMedia) {
  window.matchMedia = (query: string): MediaQueryList =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList;
}

// Nothing in jsdom has a layout, so an observer that never fires is the faithful stand-in.
if (!window.ResizeObserver) {
  window.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

// jsdom exposes plain arrays for track lists. Video.js subscribes to track changes on attach.
for (const key of ['audioTracks', 'textTracks']) {
  const prototype = HTMLMediaElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(prototype, key);
  const getTracks = descriptor?.get;
  if (!getTracks) continue;
  Object.defineProperty(prototype, key, {
    ...descriptor,
    get() {
      const tracks = getTracks.call(this);
      if (Array.isArray(tracks) && !('addEventListener' in tracks)) {
        const events = new EventTarget();
        Object.assign(tracks, {
          addEventListener: events.addEventListener.bind(events),
          removeEventListener: events.removeEventListener.bind(events),
          dispatchEvent: events.dispatchEvent.bind(events),
        });
      }
      return tracks;
    },
  });
}
