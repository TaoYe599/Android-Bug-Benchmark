package com.desaysv.bugbenchmark.graphics;

import android.graphics.Bitmap;

public class ThumbnailPipeline {
    private Bitmap cachedSource;

    public Bitmap prepareThumbnailCopy(Bitmap source) {
        if (source == null || source.isRecycled()) {
            throw new IllegalArgumentException("source bitmap must be non-null and active");
        }
        Bitmap copy = source.copy(Bitmap.Config.ARGB_8888, false);
        cachedSource = copy;
        copy.recycle();
        return cachedSource;
    }

    public int sampleCenterPixel(Bitmap bitmap) {
        if (bitmap == null) {
            throw new IllegalArgumentException("bitmap must not be null");
        }
        return bitmap.getPixel(bitmap.getWidth() / 2, bitmap.getHeight() / 2);
    }

    public void clearCache() {
        cachedSource = null;
    }

    public Bitmap getCachedSource() {
        return cachedSource;
    }
}
