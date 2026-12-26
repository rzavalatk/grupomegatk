import base64
import hashlib

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from ..models.tooth import ada_designation


@tagged("post_install", "-at_install")
class TestODentalDiagnostics(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        values = {
            'name': 'Synthetic diagnostic clinician', 'login': 'odental-diagnostic-test',
            'company_id': cls.env.company.id, 'company_ids': [(6, 0, cls.env.company.ids)],
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id,
                cls.env.ref('odental_core.group_odental_professional').id])],
        }
        if 'autopost_bills' in cls.env['res.users']._fields:
            values['autopost_bills'] = 'never'
        cls.operator = cls.env['res.users'].with_context(no_reset_password=True).create(values)
        cls.organization = cls.env["odental.organization"].create(
            {"name": "Clínica diagnóstico", "code": "DIAG", 'owner_user_id': cls.operator.id,
             "user_ids": [(4, cls.env.user.id), (4, cls.operator.id)]}
        )
        cls.professional = cls.env["odental.professional"].create(
            {"name": "Dr. Diagnóstico", "organization_ids": [(4, cls.organization.id)]}
        )
        cls.patient = cls.env["odental.patient"].create(
            {"name": "Paciente diagnóstico", "organization_id": cls.organization.id}
        )
        cls.record = cls.env["odental.clinical.record"].create(
            {"patient_id": cls.patient.id}
        )
        cls.tooth_11 = cls.env.ref("odental_diagnostics.tooth_11")

    def test_signed_odontogram_is_immutable(self):
        chart = self.env["odental.odontogram"].create(
            {
                "clinical_record_id": self.record.id,
                "professional_id": self.professional.id,
                "dentition": "permanent",
                "finding_ids": [
                    (
                        0,
                        0,
                        {
                            "tooth_id": self.tooth_11.id,
                            "surface": "mesial",
                            "condition": "caries",
                            "status": "existing",
                        },
                    )
                ],
            }
        )
        chart.action_sign()
        self.assertEqual(chart.state, "signed")
        self.assertTrue(chart.content_hash)
        with self.assertRaises(UserError):
            chart.finding_ids.write({"notes": "Alteración"})

    def test_fdi_and_ada_switch_preserves_tooth_and_signed_content(self):
        pairs = {
            "18": "1", "11": "8", "21": "9", "28": "16",
            "38": "17", "31": "24", "41": "25", "48": "32",
            "55": "A", "51": "E", "61": "F", "65": "J",
            "75": "K", "71": "O", "81": "P", "85": "T",
        }
        for fdi, ada in pairs.items():
            tooth = self.env.ref(f"odental_diagnostics.tooth_{fdi}")
            self.assertEqual(ada_designation(fdi), ada)
            self.assertEqual(tooth.ada_code, ada)
            self.assertEqual(tooth.display_name, fdi)
            self.assertEqual(tooth.with_context(odental_notation="ada").display_name, ada)
        chart = self.env["odental.odontogram"].create({
            "clinical_record_id": self.record.id,
            "professional_id": self.professional.id,
            "finding_ids": [(0, 0, {
                "tooth_id": self.tooth_11.id, "condition": "mobility",
                "status": "existing",
            })],
        })
        chart.action_sign()
        signed_hash = chart.content_hash
        chart.write({"numbering_system": "ada"})
        self.assertEqual(chart.finding_ids.tooth_id, self.tooth_11)
        self.assertEqual(chart.content_hash, signed_hash)
        self.assertEqual(chart._hash_payload(), signed_hash)

    def test_odontogram_amendment_copies_findings(self):
        chart = self.env["odental.odontogram"].create(
            {
                "clinical_record_id": self.record.id,
                "professional_id": self.professional.id,
                "finding_ids": [
                    (
                        0,
                        0,
                        {
                            "tooth_id": self.tooth_11.id,
                            "surface": "whole",
                            "condition": "healthy",
                            "status": "existing",
                        },
                    )
                ],
            }
        )
        chart.action_sign()
        action = chart.action_create_amendment()
        amendment = self.env["odental.odontogram"].browse(action["res_id"])
        self.assertEqual(amendment.version, 2)
        self.assertEqual(len(amendment.finding_ids), 1)
        amendment.amendment_reason = "Cambio clínico comprobado"
        amendment.action_sign()
        self.assertEqual(amendment.state, "signed")

    def test_primary_tooth_rejected_in_permanent_chart(self):
        tooth_51 = self.env.ref("odental_diagnostics.tooth_51")
        chart = self.env["odental.odontogram"].create(
            {
                "clinical_record_id": self.record.id,
                "professional_id": self.professional.id,
                "dentition": "permanent",
            }
        )
        with self.env.cr.savepoint(), self.assertRaises(ValidationError):
            self.env["odental.odontogram.finding"].create(
                {
                    "odontogram_id": chart.id,
                    "tooth_id": tooth_51.id,
                    "surface": "whole",
                    "condition": "healthy",
                }
            )

    def test_finalized_image_hash_and_immutability(self):
        content = b"O Dental clinical image test"
        image = self.env["odental.clinical.image"].create(
            {
                "clinical_record_id": self.record.id,
                "professional_id": self.professional.id,
                "category": "intraoral_photo",
                "modality": "PHOTO",
                "filename": "test.jpg",
                "file_data": base64.b64encode(content).decode("ascii"),
            }
        )
        self.assertEqual(image.file_size, len(content))
        self.assertEqual(image.file_hash, hashlib.sha256(content).hexdigest())
        self.assertEqual(image.file_data.content, content)
        image.action_finalize()
        self.assertEqual(image.state, "final")
        with self.assertRaises(UserError):
            image.write({"notes": "Alteración posterior"})

    def _chart(self):
        return self.env['odental.odontogram'].with_user(self.operator).create({
            'clinical_record_id': self.record.id, 'professional_id': self.professional.id,
            'finding_ids': [(0, 0, {'tooth_id': self.tooth_11.id, 'condition': 'healthy'})],
        })

    def _image(self):
        return self.env['odental.clinical.image'].with_user(self.operator).create({
            'clinical_record_id': self.record.id, 'professional_id': self.professional.id,
            'category': 'document', 'filename': 'synthetic.txt',
            'file_data': base64.b64encode(b'Synthetic test document').decode("ascii"),
        })

    def test_context_cannot_change_signed_chart(self):
        chart = self._chart()
        chart.action_sign()
        for values in ({'summary': 'Altered'}, {'state': 'draft'}, {'content_hash': 'fake'}):
            with self.assertRaises(UserError):
                chart.with_context(allow_odontogram_transition=True).write(values)
        self.assertEqual(chart.content_hash, chart._hash_payload())

    def test_chart_creation_cannot_bypass_signing(self):
        chart = self._chart()
        values = {'clinical_record_id': self.record.id, 'professional_id': self.professional.id}
        with self.assertRaises(UserError):
            chart.create(dict(values, state='signed'))
        with self.assertRaises(UserError):
            chart.with_context(default_state='signed').create(values)
        with self.assertRaises(UserError):
            chart.with_context(default_content_hash='fake').create(values)
        with self.assertRaises(UserError):
            chart.write({'signed_by_user_id': self.operator.id})

    def test_finding_defaults_cannot_modify_signed_chart(self):
        chart = self._chart()
        chart.action_sign()
        findings = self.env['odental.odontogram.finding'].with_user(self.operator)
        with self.assertRaises(UserError):
            findings.with_context(default_odontogram_id=chart.id).create({
                'tooth_id': self.tooth_11.id, 'condition': 'caries'})

    def test_image_context_and_metadata_are_protected(self):
        image = self._image()
        with self.assertRaises(UserError):
            image.write({'file_hash': 'fake'})
        with self.assertRaises(UserError):
            image.write({'finalized_by_user_id': self.operator.id})
        replacement = b"Draft replacement"
        image.write({"file_data": base64.b64encode(replacement).decode("ascii"), "filename": "scan.dcm"})
        self.assertEqual(image.file_hash, hashlib.sha256(replacement).hexdigest())
        self.assertEqual(image.file_data.content, replacement)
        self.assertEqual(image.mimetype, "application/dicom")
        image.write({"filename": "scan.txt"})
        self.assertEqual(image.mimetype, "text/plain")
        self.assertEqual(image.file_hash, hashlib.sha256(replacement).hexdigest())
        with self.env.cr.savepoint(), self.assertRaises(ValidationError):
            image.write({"file_data": ""})
        image.action_finalize()
        original_hash = image.file_hash
        for values in ({'file_data': base64.b64encode(b'Altered').decode("ascii")}, {'state': 'draft'},
                       {'file_hash': 'fake'}, {'active': False}):
            with self.assertRaises(UserError):
                image.with_context(allow_image_transition=True).write(values)
        image.action_archive_clinical()
        self.assertEqual(image.state, 'archived')
        self.assertFalse(image.active)
        self.assertEqual(image.file_hash, original_hash)
        with self.assertRaises(UserError):
            image.unlink()
        events = self.env['odental.clinical.audit'].search([
            ('record_res_id', '=', image.id), ('model_name', '=', image._name)])
        self.assertTrue({'image_finalized', 'image_archived'}.issubset(set(events.mapped('event_type'))))

    def test_image_creation_requires_finalization_action(self):
        values = {'clinical_record_id': self.record.id, 'professional_id': self.professional.id,
                  'category': 'document', 'filename': 'synthetic.txt',
                  'file_data': base64.b64encode(b'Synthetic test document').decode("ascii")}
        images = self.env['odental.clinical.image'].with_user(self.operator)
        with self.assertRaises(UserError):
            images.create(dict(values, state='final'))
        with self.assertRaises(UserError):
            images.with_context(default_state='final').create(values)
        with self.assertRaises(UserError):
            images.with_context(default_finalized_by_user_id=self.operator.id).create(values)

    def test_diagnostics_hidden_from_unrelated_clinician(self):
        outsider = self.operator.with_context(no_reset_password=True).copy({
            'login': 'odental-diagnostic-outsider', 'name': 'Synthetic outsider'})
        chart, image = self._chart(), self._image()
        for record, field in ((chart, 'summary'), (chart.finding_ids, 'notes'), (image, 'file_data')):
            with self.assertRaises(AccessError):
                record.with_user(outsider).read([field])


    def test_native_binary_upload_and_attachment_isolation(self):
        image = self._image()
        content = b"Native fixture"
        values = {
            "clinical_record_id": self.record.id,
            "professional_id": self.professional.id,
            "category": "document",
            "filename": "fixture.txt",
        }
        native = image.create(dict(values, file_data={
            "content": base64.b64encode(content).decode("ascii"), "filename": "fixture.txt",
        }))
        self.assertEqual(native.file_data.content, content)
        self.assertEqual(native.file_hash, hashlib.sha256(content).hexdigest())
        copied = image.create(dict(values, file_data=native.file_data))
        self.assertEqual(copied.file_hash, native.file_hash)
        native.action_finalize()
        attachment = self.env["ir.attachment"].sudo().search([
            ("res_model", "=", native._name), ("res_id", "=", native.id),
            ("res_field", "=", "file_data"),
        ])
        self.assertEqual(len(attachment), 1)
        outsider = self.operator.with_context(no_reset_password=True).copy({
            "login": "odental-attachment-outsider", "name": "Synthetic attachment outsider",
        })
        with self.assertRaises(AccessError):
            attachment.with_user(outsider).read(["raw"])
        # Direct attachment access must not allow an alternate route around finalization.
        with self.env.cr.savepoint(), self.assertRaises((AccessError, UserError)):
            attachment.with_user(self.operator).write({"raw": b"Tampered content"})
        with self.env.cr.savepoint(), self.assertRaises((AccessError, UserError)):
            attachment.with_user(self.operator).unlink()
        target = {"res_model": native._name, "res_id": native.id, "res_field": "file_data"}
        with self.env.cr.savepoint(), self.assertRaises((AccessError, UserError)):
            self.env["ir.attachment"].with_user(self.operator).create(dict(
                target, name="Duplicate", raw=b"Replacement",
            ))
        other = self.env["ir.attachment"].sudo().search([
            ("res_model", "=", copied._name), ("res_id", "=", copied.id),
            ("res_field", "=", "file_data"),
        ])
        with self.env.cr.savepoint(), self.assertRaises((AccessError, UserError)):
            other.with_user(self.operator).write(target)
        native.action_archive_clinical()
        with self.env.cr.savepoint(), self.assertRaises((AccessError, UserError)):
            attachment.with_user(self.operator).write({"public": True})
        self.assertEqual(native.file_data.content, content)
        self.assertEqual(native.file_hash, hashlib.sha256(content).hexdigest())
