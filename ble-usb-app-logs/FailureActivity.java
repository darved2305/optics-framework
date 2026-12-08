package org.optics.logfixture;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

public class FailureActivity extends Activity {
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        String marker = getPackageName().endsWith(".target") ? "CHECKOUT" : "OTHER_APP";
        if (getIntent().getBooleanExtra("emit_noise", false)) {
            Log.e("OpticsFixture", "OTHER_APP failure while checkout is under test");
            finish();
            return;
        }
        LinearLayout layout = new LinearLayout(this);
        layout.setGravity(Gravity.CENTER);
        layout.setOrientation(LinearLayout.VERTICAL);
        TextView state = new TextView(this);
        state.setText("Checkout ready");
        state.setTypeface(null, Typeface.BOLD);
        state.setTextSize(30);
        layout.addView(state);
        Button button = new Button(this);
        button.setText("Submit order");
        button.setOnClickListener(view -> {
            state.setText("Checkout failed");
            button.setEnabled(false);
            Log.e("OpticsFixture", marker + "_FAILED gateway=simulated_timeout secret=optics-fixture-only-v6Q8");
            if (getIntent().getBooleanExtra("fatal", false)) {
                throw new IllegalStateException("OPTICS_CONTROLLED_CRASH checkout submit failed");
            }
            sendBroadcast(new Intent(this, Secondary.class));
        });
        layout.addView(button);
        setContentView(layout);
    }

    public static class Secondary extends BroadcastReceiver {
        @Override public void onReceive(Context context, Intent intent) {
            Log.w("OpticsFixture", "CHECKOUT_SECONDARY retry queue stopped");
        }
    }
}
