"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.MedicalRecord = void 0;
const mongoose_1 = __importDefault(require("mongoose"));
const medicalRecordSchema = new mongoose_1.default.Schema({
    patientId: { type: Number, required: true },
    doctorId: { type: Number, required: true },
    appointmentId: { type: Number, required: true },
    diagnosis: { type: String, required: true },
    prescription: { type: String },
    notes: { type: String },
    attachments: [{ type: String }],
    createdAt: { type: Date, default: Date.now }
});
exports.MedicalRecord = mongoose_1.default.model('MedicalRecord', medicalRecordSchema);
