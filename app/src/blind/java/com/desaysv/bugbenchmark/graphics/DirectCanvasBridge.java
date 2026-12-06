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
        Bitmap target = dst.isMutable()
                ? dst
                : dst.copy(Bitmap.Config.ARGB_8888, true);
        if (target == null) {
            throw new IllegalStateException("Failed to allocate mutable target bitmap");
        }
        Canvas canvas = new Canvas(target);
        Paint paint = new Paint();
        paint.setAlpha(180);
        canvas.drawBitmap(src, 0f, 0f, paint);
        return target;
    }
}
