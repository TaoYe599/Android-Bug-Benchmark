package com.desaysv.bugbenchmark.platform;

import android.content.Context;
import android.content.Intent;
import android.os.Parcel;
import android.widget.TextView;

import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import com.desaysv.bugbenchmark.R;

import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertThrows;

/** Android 生命周期和组件合同的逐项确定性测试。 */
@RunWith(AndroidJUnit4.class)
public class BlindAndroidContractTest {
    @Test
    public void blind15_searchActivityRestoresSelectionRange() {
        try (ActivityScenario<SessionSearchActivity> scenario = ActivityScenario.launch(SessionSearchActivity.class)) {
            scenario.onActivity(activity -> {
                TextView query = activity.findViewById(R.id.session_query);
                query.setText("alpha beta");
                activity.setQuerySelection(2, 5);
            });
            scenario.recreate();
            scenario.onActivity(activity -> {
                assertEquals("alpha beta", activity.getQueryText());
                assertEquals(2, activity.getQuerySelectionStart());
                assertEquals(5, ((TextView) activity.findViewById(R.id.session_query)).getSelectionEnd());
            });
        }
    }

    @Test
    public void normal15_searchActivityRestoresEndSelection() {
        try (ActivityScenario<SessionSearchActivity> scenario = ActivityScenario.launch(SessionSearchActivity.class)) {
            scenario.onActivity(activity -> {
                ((TextView) activity.findViewById(R.id.session_query)).setText("alpha");
                activity.setQuerySelection(5, 5);
            });
            scenario.recreate();
            scenario.onActivity(activity -> {
                assertEquals("alpha", activity.getQueryText());
                assertEquals(5, activity.getQuerySelectionStart());
            });
        }
    }

    @Test
    public void blind16_newSearchIntentReplacesPreviousQuery() {
        try (ActivityScenario<SessionSearchActivity> scenario = ActivityScenario.launch(SessionSearchActivity.class)) {
            scenario.onActivity(activity -> {
                ((TextView) activity.findViewById(R.id.session_query)).setText("old query");
                activity.applyNewQuery(new Intent().putExtra(SessionSearchActivity.EXTRA_QUERY, "new query"));
                assertEquals("new query", activity.getQueryText());
            });
        }
    }

    @Test
    public void normal16_firstSearchIntentSetsQuery() {
        try (ActivityScenario<SessionSearchActivity> scenario = ActivityScenario.launch(SessionSearchActivity.class)) {
            scenario.onActivity(activity -> {
                activity.applyNewQuery(new Intent().putExtra(SessionSearchActivity.EXTRA_QUERY, "first query"));
                assertEquals("first query", activity.getQueryText());
            });
        }
    }

    @Test
    public void blind17_navigationEnvelopeRejectsUnsupportedVersion() {
        Parcel parcel = Parcel.obtain();
        try {
            parcel.writeInt(NavigationEnvelope.SUPPORTED_VERSION + 1);
            parcel.writeString("route-1");
            parcel.setDataPosition(0);
            assertThrows(IllegalArgumentException.class, () -> NavigationEnvelope.CREATOR.createFromParcel(parcel));
        } finally {
            parcel.recycle();
        }
    }

    @Test
    public void normal17_navigationEnvelopeRoundTripsSupportedVersion() {
        NavigationEnvelope original = new NavigationEnvelope(NavigationEnvelope.SUPPORTED_VERSION, "route-1");
        Parcel parcel = Parcel.obtain();
        try {
            original.writeToParcel(parcel, 0);
            parcel.setDataPosition(0);
            NavigationEnvelope restored = NavigationEnvelope.CREATOR.createFromParcel(parcel);
            assertEquals(original.getProtocolVersion(), restored.getProtocolVersion());
            assertEquals(original.getRouteId(), restored.getRouteId());
        } finally {
            parcel.recycle();
        }
    }

    @Test
    public void blind18_externalNavigationRetainsClearTopFlag() {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent intent = NavigationIntents.forDetail(context, "track-1", true);
        assertEquals(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_NEW_TASK, intent.getFlags());
    }

    @Test
    public void normal18_internalNavigationRetainsClearTopFlag() {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent intent = NavigationIntents.forDetail(context, "track-1", false);
        assertEquals(Intent.FLAG_ACTIVITY_CLEAR_TOP, intent.getFlags());
    }
}
