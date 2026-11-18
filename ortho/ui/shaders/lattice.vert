#version 330 core

layout (location = 0) in vec3 aPos;
layout (location = 1) in float aShell;

uniform mat4 uProjection;
uniform mat4 uView;
uniform mat4 uModel;
uniform float uTime;
uniform float uState; // 0.0 = SCANNING, 1.0 = THINKING, 2.0 = ANSWERING
uniform float uPulse;

out vec4 vColor;
out float vPointSize;

// Curl-noise inspired vector field perturbation
vec3 curlNoiseField(vec3 p, float t) {
    float speed = (uState == 1.0) ? 2.4 : 1.0;
    float time = t * speed;
    return vec3(
        sin(p.y * 2.2 + time) * cos(p.z * 1.8),
        sin(p.z * 2.0 + time) * cos(p.x * 1.7),
        sin(p.x * 2.1 + time) * cos(p.y * 1.9)
    ) * 0.18;
}

void main() {
    vec3 animatedPos = aPos;
    
    // Non-linear shell displacement
    if (aShell > 0.5) {
        animatedPos += curlNoiseField(aPos, uTime);
    } else {
        // High frequency core jitter
        animatedPos += sin(aPos * 8.0 + uTime * 4.0) * 0.04;
    }
    
    // Global orbital rotation
    float rotAngle = uTime * ((uState == 1.0) ? 1.5 : 0.6);
    mat3 rotY = mat3(
        cos(rotAngle), 0.0, sin(rotAngle),
        0.0,           1.0, 0.0,
        -sin(rotAngle),0.0, cos(rotAngle)
    );
    animatedPos = rotY * animatedPos;

    vec4 viewPos = uView * uModel * vec4(animatedPos, 1.0);
    gl_Position = uProjection * viewPos;

    // Shell color classification
    if (aShell < 0.5) {
        // Core Nucleus: Intense White-Cyan
        vColor = vec4(0.88, 0.98, 1.0, 0.95);
        vPointSize = 6.0 + uPulse * 2.0;
    } else if (aShell < 1.5) {
        // Synaptic Cortex: Electric Cyan to Azure
        float t = sin(uTime * 3.0 + aPos.y * 4.0) * 0.5 + 0.5;
        vec3 cortexColor = mix(vec3(0.0, 0.9, 1.0), vec3(0.0, 0.45, 1.0), t);
        vColor = vec4(cortexColor, 0.80);
        vPointSize = 4.2 + uPulse * 1.5;
    } else {
        // Outer Corona: Deep Cobalt fading radially
        vColor = vec4(0.0, 0.25, 0.75, 0.45);
        vPointSize = 3.0;
    }

    // Attenuate point size by distance
    float dist = length(viewPos.xyz);
    vPointSize = max(1.5, vPointSize * (300.0 / max(1.0, dist)));
}
