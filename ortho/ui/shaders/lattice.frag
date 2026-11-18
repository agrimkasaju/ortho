#version 330 core

in vec4 vColor;
in float vPointSize;

out vec4 FragColor;

void main() {
    // Transform square point sprite to radial Gaussian soft circle
    vec2 coord = gl_PointCoord - vec2(0.5);
    float dist = length(coord);
    if (dist > 0.5) {
        discard;
    }

    // Exponential Gaussian falloff for volumetric holographic glow
    float alpha = exp(-dist * dist * 12.0) * vColor.a;

    // Premultiplied alpha for additive transparency
    FragColor = vec4(vColor.rgb * alpha, alpha);
}
