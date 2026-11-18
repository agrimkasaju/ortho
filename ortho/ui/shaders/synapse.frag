#version 330 core

in float vAlpha;
out vec4 FragColor;

uniform float uTime;
uniform float uState;

void main() {
    float pulse = sin(uTime * 4.0) * 0.2 + 0.8;
    float alpha = exp(-3.2 * vAlpha) * 0.45 * pulse;
    
    if (uState == 1.0) {
        alpha *= 1.6;
    }

    vec3 cyanLine = vec3(0.0, 0.85, 1.0);
    // Premultiplied alpha
    FragColor = vec4(cyanLine * alpha, alpha);
}
