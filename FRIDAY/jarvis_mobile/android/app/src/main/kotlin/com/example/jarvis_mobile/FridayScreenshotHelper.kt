package com.example.jarvis_mobile

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Handler
import android.os.Looper
import android.util.DisplayMetrics
import android.view.WindowManager
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.FileOutputStream
import java.nio.Buffer

/**
 * Full-screen capture using [MediaProjection] + [VirtualDisplay].
 * The system shows a permission dialog; this is required by Android for screen capture.
 */
class FridayScreenshotHelper(
    private val activity: Activity,
) {
    private val mainHandler = Handler(Looper.getMainLooper())

    companion object {
        const val REQ_MEDIA_PROJECTION = 0x4652
        private var waitingResult: MethodChannel.Result? = null
    }

    fun requestCapture(result: MethodChannel.Result) {
        if (waitingResult != null) {
            result.error("BUSY", "Another screenshot is in progress", null)
            return
        }
        waitingResult = result
        val mgr = activity.getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        @Suppress("DEPRECATION")
        activity.startActivityForResult(mgr.createScreenCaptureIntent(), REQ_MEDIA_PROJECTION)
    }

    fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode != REQ_MEDIA_PROJECTION) return
        val res = waitingResult
        if (resultCode != Activity.RESULT_OK || data == null) {
            waitingResult = null
            res?.error("DENIED", "Screen capture permission not granted", null)
            return
        }
        val mgr = activity.getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        val mp = mgr.getMediaProjection(resultCode, data)
        startOneShotCapture(mp, res)
    }

    private fun startOneShotCapture(mp: MediaProjection?, result: MethodChannel.Result?) {
        if (mp == null) {
            waitingResult = null
            result?.error("FAILED", "MediaProjection unavailable", null)
            return
        }
        val wm = activity.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        wm.defaultDisplay.getRealMetrics(metrics)
        val w = metrics.widthPixels
        val h = metrics.heightPixels
        val density = metrics.densityDpi

        val reader = ImageReader.newInstance(w, h, android.graphics.PixelFormat.RGBA_8888, 3)
        val vdNullable = mp.createVirtualDisplay(
            "friday-cap",
            w,
            h,
            density,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            reader.surface,
            null,
            mainHandler,
        )
        if (vdNullable == null) {
            try {
                reader.close()
            } catch (_: Exception) {
            }
            try {
                mp.stop()
            } catch (_: Exception) {
            }
            waitingResult = null
            result?.error("FAILED", "Could not create virtual display", null)
            return
        }
        val vd: VirtualDisplay = vdNullable

        var finished = false
        fun finishOk(file: File, width: Int, height: Int) {
            if (finished) return
            finished = true
            try {
                vd.release()
            } catch (_: Exception) {
            }
            try {
                reader.close()
            } catch (_: Exception) {
            }
            try {
                mp.stop()
            } catch (_: Exception) {
            }
            waitingResult = null
            result?.success(
                mapOf(
                    "path" to file.absolutePath,
                    "width" to width,
                    "height" to height,
                    "bytes" to file.length(),
                    "mime" to "image/png",
                ),
            )
        }

        fun finishErr(code: String, msg: String?) {
            if (finished) return
            finished = true
            try {
                vd.release()
            } catch (_: Exception) {
            }
            try {
                reader.close()
            } catch (_: Exception) {
            }
            try {
                mp.stop()
            } catch (_: Exception) {
            }
            waitingResult = null
            result?.error(code, msg, null)
        }

        reader.setOnImageAvailableListener({ ir ->
            var image: Image? = null
            try {
                image = ir.acquireLatestImage()
                if (image == null) {
                    mainHandler.postDelayed({
                        try {
                            val retry = ir.acquireLatestImage()
                            if (retry == null) {
                                finishErr("FAILED", "No framebuffer image")
                            } else {
                                saveImage(
                                    retry,
                                    { f, iw, ih -> finishOk(f, iw, ih) },
                                    { c, m -> finishErr(c, m) },
                                )
                            }
                        } catch (e: Exception) {
                            finishErr("FAILED", e.message)
                        }
                    }, 120)
                    return@setOnImageAvailableListener
                }
                saveImage(
                    image,
                    { f, iw, ih -> finishOk(f, iw, ih) },
                    { c, m -> finishErr(c, m) },
                )
            } catch (e: Exception) {
                finishErr("FAILED", e.message)
            }
        }, mainHandler)

        mainHandler.postDelayed({
            if (!finished) {
                finishErr("TIMEOUT", "Screenshot capture timed out")
            }
        }, 8000)
    }

    private fun saveImage(
        image: Image,
        ok: (File, Int, Int) -> Unit,
        err: (String, String?) -> Unit,
    ) {
        try {
            val bmp = imageToBitmap(image)
            image.close()
            val w = bmp.width
            val h = bmp.height
            val dir = File(activity.cacheDir, "friday_screenshots").apply { mkdirs() }
            val file = File(dir, "shot_${System.currentTimeMillis()}.png")
            FileOutputStream(file).use { fos ->
                bmp.compress(Bitmap.CompressFormat.PNG, 100, fos)
            }
            bmp.recycle()
            ok(file, w, h)
        } catch (e: Exception) {
            err("FAILED", e.message)
        }
    }

    private fun imageToBitmap(image: Image): Bitmap {
        val planes = image.planes
        val buffer = planes[0].buffer
        val pixelStride = planes[0].pixelStride
        val rowStride = planes[0].rowStride
        val rowPadding = rowStride - pixelStride * image.width

        val bmp = Bitmap.createBitmap(
            image.width + rowPadding / pixelStride,
            image.height,
            Bitmap.Config.ARGB_8888,
        )
        (buffer as Buffer).rewind()
        bmp.copyPixelsFromBuffer(buffer)
        if (rowPadding == 0) return bmp
        val cropped = Bitmap.createBitmap(bmp, 0, 0, image.width, image.height)
        bmp.recycle()
        return cropped
    }
}
