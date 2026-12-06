package com.desaysv.bugbenchmark.graphics;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;

/**
 * Native Skia Canvas compositing bridge for thumbnail overlays.
 */
public class DirectCanvasBridge {
    public Bitmap blendRegions(Bitmap dst, Bitmap src) {
        if (dst == null || src == null) {
            throw new IllegalArgumentException("dst and src bitmaps must not be null");
        }
        if (dst.isRecycled() || src.isRecycled()) {
            throw new IllegalArgumentException("dst and src bitmaps must not be recycled");
        }
        if (dst.getWidth() != src.getWidth() || dst.getHeight() != src.getHeight()) {
            throw new IllegalArgumentException("Bitmap dimensions must match");
        }
        Canvas canvas = new Canvas(dst);
        Paint paint = new Paint();
        paint.setAlpha(180);
        canvas.drawBitmap(src, 0f, 0f, paint);
        return dst;
    }
}
